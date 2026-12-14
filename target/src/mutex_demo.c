/*
 * mutex_demo.c - classic lock-order (ABBA) deadlock between two pthreads, on purpose.
 *
 *   config_writer   locks cfg_lock, then stats_lock
 *   stats_reporter  locks stats_lock, then cfg_lock
 * Each grabs its first mutex, waits a moment, and then blocks forever on the
 * mutex the other one holds. `pidin` only says "MUTEX"; hangwatchd reads the
 * owner of each mutex from the process and closes the cycle.
 *
 * Build with -DHANGWATCH_FIXED for the corrected version: both threads take
 * the locks in the same global order (cfg_lock, then stats_lock).
 */
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/slog2.h>

static pthread_mutex_t cfg_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_mutex_t stats_lock = PTHREAD_MUTEX_INITIALIZER;
static slog2_buffer_t log_buf;
static unsigned long cycles;

static void log_init(void)
{
    slog2_buffer_set_config_t cfg;
    memset(&cfg, 0, sizeof cfg);
    cfg.buffer_set_name = "lens_mutex";
    cfg.num_buffers = 1;
    cfg.verbosity_level = SLOG2_INFO;
    cfg.buffer_config[0].buffer_name = "main";
    cfg.buffer_config[0].num_pages = 4;
    if (slog2_register(&cfg, &log_buf, 0) == -1) {
        fprintf(stderr, "slog2_register failed: %s\n", strerror(errno));
    }
}

static void lock_pair(pthread_mutex_t *first, pthread_mutex_t *second)
{
    pthread_mutex_lock(first);
    usleep(200000); /* hold the first lock long enough for the other thread to take its own */
    pthread_mutex_lock(second);
    cycles++;
    pthread_mutex_unlock(second);
    pthread_mutex_unlock(first);
}

static void *config_writer(void *arg)
{
    (void)arg;
    for (;;) {
        lock_pair(&cfg_lock, &stats_lock);
        usleep(100000);
    }
    return NULL;
}

static void *stats_reporter(void *arg)
{
    (void)arg;
    for (;;) {
#ifdef HANGWATCH_FIXED
        lock_pair(&cfg_lock, &stats_lock);   /* FIX: same global lock order */
#else
        lock_pair(&stats_lock, &cfg_lock);   /* BUG: reverse order -> ABBA deadlock */
#endif
        usleep(100000);
    }
    return NULL;
}

int main(void)
{
    log_init();
    pthread_setname_np(pthread_self(), "mutex_main");
    pthread_t a;
    pthread_t b;
    pthread_create(&a, NULL, config_writer, NULL);
    pthread_setname_np(a, "config_writer");
    pthread_create(&b, NULL, stats_reporter, NULL);
    pthread_setname_np(b, "stats_reporter");
    slog2f(log_buf, 0, SLOG2_INFO, "mutex_demo running (2 threads, 2 locks)");
    unsigned long last = 0;
    for (;;) {
        sleep(2);
        if (cycles == last) {
            slog2f(log_buf, 0, SLOG2_ERROR, "no progress for 2 s: worker threads stuck (%lu cycles)", cycles);
        }
        last = cycles;
    }
}
