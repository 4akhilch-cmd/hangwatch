/*
 * inversion_demo.c - priority inversion through message passing, on purpose.
 *
 * QNX normally prevents this: a server that receives a message runs at the
 * client's priority (priority inheritance on message passing). Creating the
 * channel with _NTO_CHF_FIXED_PRIORITY turns that off, and the classic
 * inversion comes back:
 *   brake_ctl     FIFO 40  MsgSend()s a request every 10 ms (REPLY-blocked)
 *   actuator_srv  RR   10  serves it (5 ms of work), but stays at priority 10
 *   infotainment  FIFO 20  busy 950 ms / idle 50 ms, preempts the server
 * All three are pinned to CPU 1, so brake_ctl (prio 40) waits behind a
 * prio-20 job: `pidin` shows brake_ctl REPLY-blocked and actuator_srv READY.
 *
 * Build with -DHANGWATCH_FIXED: the channel keeps QNX's default priority
 * inheritance, actuator_srv runs at 40 while serving brake_ctl, no misses.
 */
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/neutrino.h>
#include <sys/slog2.h>

#define CPU1_MASK   0x2u
#define PERIOD_NS   10000000LL
#define WORK_NS     5000000LL
#define DEADLINE_MS 20

#ifdef HANGWATCH_FIXED
#define CHAN_FLAGS 0                       /* FIX: keep priority inheritance */
#else
#define CHAN_FLAGS _NTO_CHF_FIXED_PRIORITY /* BUG: server never inherits the client's priority */
#endif

static slog2_buffer_t log_buf;
static int chid;

static int64_t now_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

static void spin(int64_t ns)
{
    volatile uint64_t acc = 0;
    int64_t until = now_ns() + ns;
    while (now_ns() < until) {
        acc = acc * 6364136223846793005ULL + 1;
    }
}

static void pin(void)
{
    ThreadCtl(_NTO_TCTL_RUNMASK, (void *)(uintptr_t)CPU1_MASK);
}

static void *actuator_srv(void *arg)
{
    (void)arg;
    pin();
    for (;;) {
        char msg[16];
        rcvid_t rcvid = MsgReceive(chid, msg, sizeof msg, NULL);
        if (rcvid > 0) {
            spin(WORK_NS);
            MsgReply(rcvid, EOK, "ok", 3);
        }
    }
    return NULL;
}

static void *brake_ctl(void *arg)
{
    (void)arg;
    pin();
    int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    unsigned late = 0;
    int64_t worst = 0;
    int64_t last_report = now_ns();
    for (;;) {
        int64_t t0 = now_ns();
        char reply[4];
        MsgSend(coid, "brake", 6, reply, sizeof reply);
        int64_t ms = (now_ns() - t0) / 1000000LL;
        if (ms > DEADLINE_MS) {
            late++;
            worst = ms > worst ? ms : worst;
        }
        if (now_ns() - last_report >= 1000000000LL && late > 0) {
            slog2f(log_buf, 0, SLOG2_ERROR,
                   "brake_ctl deadline miss: %u requests over %d ms in last second, worst %lld ms",
                   late, DEADLINE_MS, (long long)worst);
            late = 0;
            worst = 0;
            last_report = now_ns();
        }
        usleep(PERIOD_NS / 1000);
    }
    return NULL;
}

static void *infotainment(void *arg)
{
    (void)arg;
    pin();
    sleep(2);
    for (;;) {
        spin(950000000LL);
        usleep(50000);
    }
    return NULL;
}

static void start(const char *name, int policy, int prio, void *(*fn)(void *))
{
    pthread_attr_t attr;
    struct sched_param sp = { .sched_priority = prio };
    pthread_t t;
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, policy);
    pthread_attr_setschedparam(&attr, &sp);
    if (pthread_create(&t, &attr, fn, NULL) == EOK) {
        pthread_setname_np(t, name);
    }
    pthread_attr_destroy(&attr);
}

int main(void)
{
    slog2_buffer_set_config_t cfg;
    memset(&cfg, 0, sizeof cfg);
    cfg.buffer_set_name = "lens_inversion";
    cfg.num_buffers = 1;
    cfg.verbosity_level = SLOG2_INFO;
    cfg.buffer_config[0].buffer_name = "main";
    cfg.buffer_config[0].num_pages = 4;
    slog2_register(&cfg, &log_buf, 0);
    pthread_setname_np(pthread_self(), "inv_main");
    chid = ChannelCreate(CHAN_FLAGS);
    if (chid == -1) {
        fprintf(stderr, "ChannelCreate: %s\n", strerror(errno));
        return EXIT_FAILURE;
    }
    slog2f(log_buf, 0, SLOG2_INFO, "inversion_demo: channel flags %#x", (unsigned)CHAN_FLAGS);
    start("actuator_srv", SCHED_RR, 10, actuator_srv);
    start("brake_ctl", SCHED_FIFO, 40, brake_ctl);
    start("infotainment", SCHED_FIFO, 20, infotainment);
    for (;;) {
        pause();
    }
}
