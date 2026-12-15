/*
 * hangwatchd - on-target hang detector for QNX 8.0.
 *
 *   hangwatchd [-i interval_ms] [-n confirm_scans] [-t trace_seconds]
 *
 * A scanner thread reads every thread's state through procfs once per
 * interval, builds the IPC and mutex wait-for graphs and finds cycles.
 * A cycle seen for `confirm_scans` consecutive scans is a confirmed hang:
 * it is logged once to slog2 (buffer set "hangwatchd") with the members.
 *
 * With -t, a confirmed hang also starts `tracelogger` for that many seconds,
 * so a kernel trace of the hung system is ready for the System Profiler.
 * With -x CMD, a confirmed hang runs `sh -c CMD hangwatch KIND PID...` once
 * (e.g. kill the hung process so HAM or a supervisor restarts it) and slog2
 * records how many ms after it the hang cleared.
 *
 * The daemon is a QNX resource manager: `cat /dev/hangwatch` returns the
 * latest snapshot as JSON, which the Hangwatch host tool collects over SSH.
 */
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include <spawn.h>
#include <sys/slog2.h>

#include "hw.h"

#define JSON_CAP (256 * 1024)

static struct hw_snapshot snaps[2];
static char               json[JSON_CAP];
static size_t             json_len;
static pthread_mutex_t    json_lock = PTHREAD_MUTEX_INITIALIZER;
static unsigned           interval_ms = 1000;
static unsigned           confirm_scans = 3;
static unsigned           trace_s;            /* 0 = no automatic kernel trace */
static char               trace_path[64];
static uint64_t           trace_at_ms;
static const char        *recover_cmd;        /* -x: shell command run on a confirmed hang */
static uint64_t           recover_at_ms;      /* when it ran; 0 = none pending */
static enum hw_kind       recover_kind;
extern char             **environ;
static slog2_buffer_t     log_buf;

static resmgr_connect_funcs_t connect_funcs;
static resmgr_io_funcs_t      io_funcs;
static iofunc_attr_t          attr;

static void log_cycle(const struct hw_cycle *c)
{
    char members[256] = "";
    size_t len = 0;
    for (int i = 0; i < c->n && len < sizeof members; i++) {
        int n = snprintf(members + len, sizeof members - len, "%s%d/%d",
                         i ? " -> " : "", (int)c->pid[i], c->tid[i]);
        len += n > 0 ? (size_t)n : 0;
    }
    slog2f(log_buf, 0, SLOG2_CRITICAL, "HANG %s cycle confirmed after %u scans: %s",
           c->kind == HW_KIND_IPC ? "ipc" : "mutex", c->seen, members);
}

/* Start tracelogger once per minute at most, while the hang is still present. */
static void start_trace(const struct hw_snapshot *s, const struct hw_cycle *c)
{
    if (trace_s == 0 || (trace_at_ms != 0 && s->uptime_ms - trace_at_ms < 60000u)) {
        return;
    }
    char secs[16];
    snprintf(secs, sizeof secs, "%u", trace_s);
    snprintf(trace_path, sizeof trace_path, "/tmp/hangwatch-%s-%llu.kev",
             c->kind == HW_KIND_IPC ? "ipc" : "mutex", (unsigned long long)s->uptime_ms);
    char *argv[] = { "tracelogger", "-s", secs, "-f", trace_path, NULL };
    pid_t pid;
    if (posix_spawnp(&pid, "tracelogger", NULL, NULL, argv, environ) == 0) {
        trace_at_ms = s->uptime_ms;
        slog2f(log_buf, 0, SLOG2_WARNING, "kernel trace of the hang (%u s) for System Profiler: %s",
               trace_s, trace_path);
    } else {
        trace_path[0] = '\0';
    }
}

/* -x: run the recovery action as `sh -c CMD hangwatch KIND PID...`. */
static void start_recovery(const struct hw_snapshot *s, const struct hw_cycle *c)
{
    if (recover_cmd == NULL || recover_at_ms != 0) {
        return;
    }
    char pids[HW_MAX_MEMBERS][16];
    char *argv[5 + HW_MAX_MEMBERS] = { "sh", "-c", (char *)recover_cmd, "hangwatch",
                                       c->kind == HW_KIND_IPC ? "ipc" : "mutex" };
    int n = 5;
    for (int i = 0; i < c->n && i < HW_MAX_MEMBERS; i++) {
        snprintf(pids[i], sizeof pids[i], "%d", (int)c->pid[i]);
        argv[n++] = pids[i];
    }
    argv[n] = NULL;
    pid_t pid;
    if (posix_spawnp(&pid, "sh", NULL, NULL, argv, environ) == 0) {
        recover_at_ms = s->uptime_ms;
        recover_kind = c->kind;
        slog2f(log_buf, 0, SLOG2_WARNING, "recovery action started (pid %d): %s",
               (int)pid, recover_cmd);
    }
}

/* Log how long the hang took to clear after the recovery action ran. */
static void check_recovered(const struct hw_snapshot *s)
{
    if (recover_at_ms == 0) {
        return;
    }
    for (int k = 0; k < s->ncycles; k++) {
        if (s->c[k].kind == recover_kind) {
            return;
        }
    }
    slog2f(log_buf, 0, SLOG2_CRITICAL, "HANG %s cleared %llu ms after recovery action",
           recover_kind == HW_KIND_IPC ? "ipc" : "mutex",
           (unsigned long long)(s->uptime_ms - recover_at_ms));
    recover_at_ms = 0;
}

static void *scanner(void *arg)
{
    (void)arg;
    pthread_setname_np(pthread_self(), "hw_scanner");
    int cur = 0;
    const struct hw_snapshot *prev = NULL;
    for (;;) {
        struct hw_snapshot *s = &snaps[cur];
        if (hw_scan(s, prev, interval_ms) == 0) {
            hw_find_cycles(s, prev);
            for (int k = 0; k < s->ncycles; k++) {
                if (s->c[k].seen == confirm_scans) {
                    log_cycle(&s->c[k]);
                    start_trace(s, &s->c[k]);
                    start_recovery(s, &s->c[k]);
                }
            }
            check_recovered(s);
            pthread_mutex_lock(&json_lock);
            json_len = hw_to_json(s, json, sizeof json, trace_path);
            pthread_mutex_unlock(&json_lock);
            prev = s;
            cur ^= 1;
        }
        usleep(interval_ms * 1000u);
    }
    return NULL;
}

static int io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb)
{
    int status = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (status != EOK) {
        return status;
    }
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) {
        return ENOSYS;
    }
    pthread_mutex_lock(&json_lock);
    size_t off = (size_t)ocb->offset;
    size_t n = off < json_len ? json_len - off : 0;
    if (n > (size_t)msg->i.nbytes) {
        n = (size_t)msg->i.nbytes;
    }
    _IO_SET_READ_NBYTES(ctp, n);
    if (n > 0) {
        SETIOV(ctp->iov, json + off, n);
        resmgr_msgreplyv(ctp, ctp->iov, 1);
    } else {
        resmgr_msgreplyv(ctp, NULL, 0);
    }
    pthread_mutex_unlock(&json_lock);
    ocb->offset += (off_t)n;
    return _RESMGR_NOREPLY;
}

static int setup_log(void)
{
    slog2_buffer_set_config_t cfg;
    memset(&cfg, 0, sizeof cfg);
    cfg.num_buffers = 1;
    cfg.buffer_set_name = "hangwatchd";
    cfg.verbosity_level = SLOG2_INFO;
    cfg.buffer_config[0].buffer_name = "main";
    cfg.buffer_config[0].num_pages = 4;
    return slog2_register(&cfg, &log_buf, 0);
}

static void parse_args(int argc, char **argv)
{
    int opt;
    while ((opt = getopt(argc, argv, "i:n:t:x:")) != -1) {
        if (opt == 'i') {
            interval_ms = (unsigned)strtoul(optarg, NULL, 10);
        } else if (opt == 'n') {
            confirm_scans = (unsigned)strtoul(optarg, NULL, 10);
        } else if (opt == 't') {
            trace_s = (unsigned)strtoul(optarg, NULL, 10);
        } else if (opt == 'x') {
            recover_cmd = optarg;
        }
    }
    if (interval_ms < 100) {
        interval_ms = 100;
    }
    if (confirm_scans < 1) {
        confirm_scans = 1;
    }
}

int main(int argc, char **argv)
{
    parse_args(argc, argv);
    signal(SIGCHLD, SIG_IGN); /* reap tracelogger children automatically */
    if (setup_log() != 0) {
        fprintf(stderr, "hangwatchd: slog2_register failed\n");
    }
    dispatch_t *dpp = dispatch_create();
    if (dpp == NULL) {
        perror("dispatch_create");
        return EXIT_FAILURE;
    }
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect_funcs, _RESMGR_IO_NFUNCS, &io_funcs);
    io_funcs.read = io_read;
    iofunc_attr_init(&attr, S_IFREG | 0444, NULL, NULL);
    if (resmgr_attach(dpp, NULL, "/dev/hangwatch", _FTYPE_ANY, 0,
                      &connect_funcs, &io_funcs, &attr) == -1) {
        perror("resmgr_attach /dev/hangwatch");
        return EXIT_FAILURE;
    }
    char release[64];
    if (!hw_version_guard(release, sizeof release)) {
        slog2f(log_buf, 0, SLOG2_WARNING,
               "QNX %s: mutex owner layout verified on 8.0 only, owner reading off", release);
    }
    if (hw_drop_abilities() != 0) {
        slog2f(log_buf, 0, SLOG2_WARNING, "procmgr_ability: could not drop abilities");
    }
    pthread_t tid;
    pthread_create(&tid, NULL, scanner, NULL);
    pthread_setname_np(pthread_self(), "hw_resmgr");
    slog2f(log_buf, 0, SLOG2_INFO, "hangwatchd started on QNX %s: interval %u ms, confirm %u scans,"
           " unused abilities locked", release, interval_ms, confirm_scans);
    dispatch_context_t *ctp = dispatch_context_alloc(dpp);
    for (;;) {
        if (dispatch_block(ctp) != NULL) {
            dispatch_handler(ctp);
        }
    }
}
