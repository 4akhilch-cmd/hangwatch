/*
 * hog_demo.c - high-priority CPU hog starving a periodic control loop, on purpose.
 *
 * Both threads are pinned to CPU 1 (runmask) so the rest of the system (and ssh)
 * keeps running on CPU 0.
 *   sensor_loop         SCHED_RR   prio 10, wants to run every 10 ms
 *   telemetry_compress  SCHED_FIFO prio 60, busy 950 ms / sleeps 50 ms
 * Once the hog starts, sensor_loop sits READY most of the time and logs
 * deadline misses to slog2. `hogs` shows the hog near 100% of one CPU and
 * `pidin` shows the low-priority thread READY. QNX Lens links the two.
 *
 * Usage: hog_demo [delay_seconds_before_hog_starts]   (default 5)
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

#define CPU1_MASK      0x2u
#define PERIOD_NS      10000000LL /* 10 ms */
#define HOG_BUSY_NS    950000000LL
#define HOG_IDLE_US    50000

/* -DHANGWATCH_FIXED applies Hangwatch's fix plan: the background job runs BELOW
 * the control loop, on the other CPU, and compresses in batches with a pause. */
#ifdef HANGWATCH_FIXED
#define HOG_PRIO       5
#define HOG_CPU_MASK   0x1u
#define HOG_BATCH_NS   300000000LL
#define HOG_PAUSE_US   700000
#else
#define HOG_PRIO       60
#define HOG_CPU_MASK   CPU1_MASK
#define HOG_BATCH_NS   HOG_BUSY_NS
#define HOG_PAUSE_US   HOG_IDLE_US
#endif

static slog2_buffer_t log_buf;
static int hog_delay_s = 5;

static void log_init(void)
{
    slog2_buffer_set_config_t cfg;
    memset(&cfg, 0, sizeof cfg);
    cfg.buffer_set_name = "lens_hog";
    cfg.num_buffers = 1;
    cfg.verbosity_level = SLOG2_INFO;
    cfg.buffer_config[0].buffer_name = "main";
    cfg.buffer_config[0].num_pages = 8;
    if (slog2_register(&cfg, &log_buf, 0) == -1) {
        fprintf(stderr, "slog2_register failed: %s\n", strerror(errno));
    }
}

static int64_t now_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

static void pin_to(unsigned mask)
{
    if (ThreadCtl(_NTO_TCTL_RUNMASK, (void *)(uintptr_t)mask) == -1) {
        slog2f(log_buf, 0, SLOG2_WARNING, "runmask failed: %s", strerror(errno));
    }
}

static void *sensor_loop(void *arg)
{
    (void)arg;
    pin_to(CPU1_MASK);
    int64_t next = now_ns() + PERIOD_NS;
    int64_t last_report = now_ns();
    unsigned misses = 0;
    int64_t worst_ms = 0;
    for (;;) {
        struct timespec ts = { (time_t)(next / 1000000000LL), (long)(next % 1000000000LL) };
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL);
        int64_t late_ms = (now_ns() - next) / 1000000LL;
        if (late_ms > 5) {
            misses++;
            worst_ms = (late_ms > worst_ms) ? late_ms : worst_ms;
        }
        if (now_ns() - last_report >= 1000000000LL && misses > 0) {
            slog2f(log_buf, 0, SLOG2_ERROR,
                   "sensor_loop deadline miss: %u misses in last second, worst late by %lld ms",
                   misses, (long long)worst_ms);
            misses = 0;
            worst_ms = 0;
            last_report = now_ns();
        }
        next += PERIOD_NS;
        if (now_ns() > next) {
            next = now_ns() + PERIOD_NS; /* skip missed periods */
        }
    }
    return NULL;
}

static void *telemetry_compress(void *arg)
{
    (void)arg;
    pin_to(HOG_CPU_MASK);
    sleep((unsigned)hog_delay_s);
    slog2f(log_buf, 0, SLOG2_WARNING, "telemetry_compress started at FIFO prio %d, runmask %#x", HOG_PRIO, HOG_CPU_MASK);
    volatile uint64_t acc = 0;
    for (;;) {
        int64_t until = now_ns() + HOG_BATCH_NS;
        while (now_ns() < until) {
            acc = acc * 6364136223846793005ULL + 1442695040888963407ULL; /* "compression" */
        }
        usleep(HOG_PAUSE_US);
    }
    return NULL;
}

static int start_thread(pthread_t *t, const char *name, int policy, int prio, void *(*fn)(void *))
{
    pthread_attr_t attr;
    struct sched_param sp = { .sched_priority = prio };
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, policy);
    pthread_attr_setschedparam(&attr, &sp);
    int rc = pthread_create(t, &attr, fn, NULL);
    pthread_attr_destroy(&attr);
    if (rc == EOK) {
        pthread_setname_np(*t, name);
    }
    return rc;
}

int main(int argc, char **argv)
{
    if (argc > 1) {
        hog_delay_s = atoi(argv[1]);
    }
    log_init();
    pthread_setname_np(pthread_self(), "hog_main");
    pthread_t sensor;
    pthread_t hog;
    if (start_thread(&sensor, "sensor_loop", SCHED_RR, 10, sensor_loop) != EOK ||
        start_thread(&hog, "telemetry_compress", SCHED_FIFO, HOG_PRIO, telemetry_compress) != EOK) {
        slog2f(log_buf, 0, SLOG2_ERROR, "pthread_create failed");
        return EXIT_FAILURE;
    }
    slog2f(log_buf, 0, SLOG2_INFO, "hog_demo running; hog starts in %d s", hog_delay_s);
    pthread_join(sensor, NULL);
    return EXIT_SUCCESS;
}
