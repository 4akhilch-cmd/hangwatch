/*
 * hangwatchd - on-target hang detector for QNX 8.0.
 *
 * Shared types for the scanner (procfs), the wait-for graph and the JSON
 * snapshot served by the resource manager at /dev/hangwatch.
 */
#ifndef HW_H
#define HW_H

#include <stdint.h>
#include <stddef.h>
#include <sys/types.h>

#define HW_MAX_THREADS  4096
#define HW_MAX_CYCLES   32
#define HW_MAX_MEMBERS  16
#define HW_NAME_LEN     48

enum hw_kind { HW_KIND_IPC = 0, HW_KIND_MUTEX = 1 };

struct hw_thread {
    pid_t    pid;
    int      tid;
    char     proc[HW_NAME_LEN];   /* basename of the executable */
    char     name[HW_NAME_LEN];   /* thread name (pthread_setname_np) */
    uint8_t  prio;
    uint8_t  policy;              /* SCHED_FIFO / SCHED_RR / SCHED_OTHER / SCHED_SPORADIC */
    uint8_t  state;               /* STATE_* from <sys/states.h> */
    pid_t    blocked_pid;         /* SEND / REPLY: process blocked on */
    int      blocked_tid;         /* JOIN: thread; MUTEX: owner thread */
    uint64_t sync_addr;           /* MUTEX / CONDVAR: address of the sync object */
    char     sync_obj[HW_NAME_LEN]; /* file the sync object lives in (from /proc/<pid>/pmap) */
    uint64_t sync_off;            /* sync_addr minus that file's load base: an ELF symbol address */
    uint64_t blocked_ms;          /* time in the current blocking state */
    uint64_t sutime_ns;           /* CPU time used by this thread */
    uint32_t ready_scans;         /* consecutive scans seen READY with no CPU progress */
};

struct hw_cycle {
    enum hw_kind kind;
    int          n;
    pid_t        pid[HW_MAX_MEMBERS];
    int          tid[HW_MAX_MEMBERS];
    uint32_t     seen;            /* consecutive scans this cycle was present */
};

struct hw_snapshot {
    uint64_t         uptime_ms;
    int              ncpus;
    int              nthreads;
    struct hw_thread t[HW_MAX_THREADS];
    int              ncycles;
    struct hw_cycle  c[HW_MAX_CYCLES];
};

/* hw_scan.c */
extern int hw_owner_layout_ok; /* 0: owner word layout unverified on this release */
int  hw_version_guard(char *release, size_t cap);
int  hw_drop_abilities(void);
int  hw_scan(struct hw_snapshot *snap, const struct hw_snapshot *prev, unsigned interval_ms);

/* hw_graph.c */
void hw_find_cycles(struct hw_snapshot *snap, const struct hw_snapshot *prev);

/* hw_json.c */
size_t hw_to_json(const struct hw_snapshot *snap, char *buf, size_t cap, const char *trace);

#endif
