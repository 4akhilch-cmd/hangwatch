/*
 * hw_scan.c - read every thread's scheduling and blocking state through procfs.
 *
 * For each /proc/<pid>/ctl we iterate threads with devctl(DCMD_PROC_TIDSTATUS),
 * which returns debug_thread_t: state, priority, policy, the object the thread
 * is blocked on and nsec_since_block. For a MUTEX-blocked thread we read the
 * mutex word from the target process (/proc/<pid>/as) to learn its owner.
 */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <devctl.h>
#include <sys/neutrino.h>
#include <sys/procfs.h>
#include <sys/states.h>
#include <sys/syspage.h>

#include "hw.h"

/* sync_t.__owner of a locked mutex: _NTO_SYNC_WAITING | owner id | tid (low 16 bits), seen on QNX 8.0 */
#define OWNER_TID_MASK 0xffffu

static void basename_of(const char *path, char *out, size_t cap)
{
    const char *slash = strrchr(path, '/');
    snprintf(out, cap, "%s", slash ? slash + 1 : path);
}

static void read_exe_name(pid_t pid, char *out, size_t cap)
{
    char path[64];
    char exe[256] = "";
    snprintf(path, sizeof path, "/proc/%d/exefile", (int)pid);
    int fd = open(path, O_RDONLY);
    if (fd >= 0) {
        ssize_t n = read(fd, exe, sizeof exe - 1);
        exe[n > 0 ? n : 0] = '\0';
        close(fd);
    }
    basename_of(exe[0] ? exe : "?", out, cap);
}

static void read_thread_name(int ctl_fd, int tid, char *out, size_t cap)
{
    procfs_threadctl tc;
    memset(&tc, 0, sizeof tc);
    tc.tid = (uint32_t)tid;
    tc.cmd = _NTO_TCTL_NAME;
    struct _thread_name *tn = (struct _thread_name *)tc.data;
    tn->new_name_len = -1;
    tn->name_buf_len = (int)(sizeof tc.data - sizeof *tn);
    out[0] = '\0';
    if (devctl(ctl_fd, DCMD_PROC_THREADCTL, &tc, sizeof tc, NULL) == EOK) {
        snprintf(out, cap, "%s", tn->name_buf);
    }
}

static int read_mutex_owner(pid_t pid, uint64_t addr)
{
    char path[64];
    sync_t sync;
    if (!hw_owner_layout_ok) {
        return 0;
    }
    snprintf(path, sizeof path, "/proc/%d/as", (int)pid);
    int fd = open(path, O_RDONLY);
    if (fd < 0) {
        return 0;
    }
    ssize_t n = pread(fd, &sync, sizeof sync, (off_t)addr);
    close(fd);
    if (n != (ssize_t)sizeof sync) {
        return 0;
    }
    return (int)(sync.__owner & OWNER_TID_MASK);
}

/*
 * Find which file mapping holds `addr` (the program's .data/.bss for a global
 * mutex) and its load base, from the CSV in /proc/<pid>/pmap:
 *   vaddr,size,flags,prot,maxprot,dev,ino,offset,rsv,guardsize,refcnt,mapcnt,path,asinfo
 * The host turns base-relative offsets into symbol names with the ELF file.
 */
static void locate_sync(struct hw_thread *t)
{
    char path[64];
    char line[512];
    char obj[256] = "";
    uint64_t base = 0;
    snprintf(path, sizeof path, "/proc/%d/pmap", (int)t->pid);
    FILE *f = fopen(path, "r");
    if (f == NULL) {
        return;
    }
    while (fgets(line, sizeof line, f) != NULL) {
        unsigned long long va, sz, off;
        char name[256];
        if (sscanf(line, "%llx,%llx,%*x,%*x,%*x,%*x,%*x,%llx,%*x,%*x,%*x,%*x,%255[^,]",
                   &va, &sz, &off, name) != 4 || name[0] != '/') {
            continue;
        }
        if (off == 0 && (strcmp(name, obj) != 0 || va < base)) {
            snprintf(obj, sizeof obj, "%s", name); /* candidate load base for this file */
            base = va;
        }
        if (t->sync_addr >= va && t->sync_addr < va + sz && strcmp(name, obj) == 0) {
            const char *b = strrchr(name, '/');
            snprintf(t->sync_obj, sizeof t->sync_obj, "%.*s", HW_NAME_LEN - 1, b ? b + 1 : name);
            t->sync_off = t->sync_addr - base;
            break;
        }
    }
    fclose(f);
}

static void fill_blocking(struct hw_thread *t, const procfs_status *st)
{
    switch (t->state) {
    case STATE_SEND:
    case STATE_REPLY:
        t->blocked_pid = st->blocked.connect.pid;
        break;
    case STATE_MUTEX:
        t->sync_addr = (uint64_t)st->blocked.sync.sync;
        t->blocked_tid = read_mutex_owner(t->pid, t->sync_addr);
        locate_sync(t);
        break;
    case STATE_CONDVAR:
        t->sync_addr = (uint64_t)st->blocked.sync.sync;
        break;
    case STATE_JOIN:
        t->blocked_tid = (int)st->blocked.join.tid;
        break;
    default:
        break;
    }
}

static const struct hw_thread *find_prev(const struct hw_snapshot *prev, pid_t pid, int tid)
{
    if (prev == NULL) {
        return NULL;
    }
    for (int i = 0; i < prev->nthreads; i++) {
        if (prev->t[i].pid == pid && prev->t[i].tid == tid) {
            return &prev->t[i];
        }
    }
    return NULL;
}

/* READY with (almost) no CPU progress since the last scan: a starvation candidate. */
static void track_ready(struct hw_thread *t, const struct hw_snapshot *prev, unsigned interval_ms)
{
    const struct hw_thread *p = find_prev(prev, t->pid, t->tid);
    uint64_t budget_ns = (uint64_t)interval_ms * 10000ull; /* 1% of the interval */
    if (t->state == STATE_READY && t->prio > 0 && p != NULL && t->sutime_ns - p->sutime_ns < budget_ns) {
        t->ready_scans = p->ready_scans + 1;
    } else {
        t->ready_scans = 0;
    }
}

static void scan_process(struct hw_snapshot *snap, const struct hw_snapshot *prev,
                         pid_t pid, unsigned interval_ms)
{
    char path[64];
    snprintf(path, sizeof path, "/proc/%d/ctl", (int)pid);
    int fd = open(path, O_RDONLY);
    if (fd < 0) {
        return;
    }
    char proc[HW_NAME_LEN];
    read_exe_name(pid, proc, sizeof proc);
    procfs_status st;
    memset(&st, 0, sizeof st);
    st.tid = 1;
    while (snap->nthreads < HW_MAX_THREADS &&
           devctl(fd, DCMD_PROC_TIDSTATUS, &st, sizeof st, NULL) == EOK) {
        struct hw_thread *t = &snap->t[snap->nthreads++];
        memset(t, 0, sizeof *t);
        t->pid = pid;
        t->tid = (int)st.tid;
        snprintf(t->proc, sizeof t->proc, "%s", proc);
        read_thread_name(fd, t->tid, t->name, sizeof t->name);
        t->prio = st.priority;
        t->policy = st.policy;
        t->state = st.state;
        t->blocked_ms = st.nsec_since_block / 1000000ull;
        t->sutime_ns = st.sutime;
        fill_blocking(t, &st);
        track_ready(t, prev, interval_ms);
        st.tid++;
    }
    close(fd);
}

int hw_scan(struct hw_snapshot *snap, const struct hw_snapshot *prev, unsigned interval_ms)
{
    DIR *dir = opendir("/proc");
    if (dir == NULL) {
        return -1;
    }
    snap->nthreads = 0;
    snap->ncycles = 0;
    snap->ncpus = _syspage_ptr->num_cpu;
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    snap->uptime_ms = (uint64_t)now.tv_sec * 1000ull + (uint64_t)now.tv_nsec / 1000000ull;
    struct dirent *de;
    while ((de = readdir(dir)) != NULL) {
        char *end = NULL;
        long pid = strtol(de->d_name, &end, 10);
        if (end != de->d_name && *end == '\0' && pid > 0) {
            scan_process(snap, prev, (pid_t)pid, interval_ms);
        }
    }
    closedir(dir);
    return 0;
}
