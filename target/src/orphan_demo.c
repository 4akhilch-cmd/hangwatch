/*
 * orphan_demo.c - a mutex whose owner thread has exited: a hang with no cycle.
 *
 *   calib_loader   locks calib_lock, fails to read its calibration file and
 *                  returns from the thread on the error path without unlocking
 *   control_loop   locks calib_lock every 10 ms and blocks forever
 *
 * No two threads wait on each other, so a cycle search finds nothing. pidin
 * shows control_loop MUTEX-blocked on "pid-03", a thread id that no longer
 * exists. hangwatchd reads the owner from the mutex and sees it is gone.
 *
 * Observed on QNX 8.0: a thread that was already waiting when the owner
 * exited stays blocked forever; that is the case reproduced here.
 *
 * Build with -DHANGWATCH_FIXED for the corrected version: the error path
 * unlocks (one exit path through a cleanup label).
 */
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/slog2.h>

static pthread_mutex_t calib_lock = PTHREAD_MUTEX_INITIALIZER;
static slog2_buffer_t log_buf;
static int calib_gain = 1;

static void log_init(void)
{
    slog2_buffer_set_config_t cfg;
    memset(&cfg, 0, sizeof cfg);
    cfg.buffer_set_name = "lens_orphan";
    cfg.num_buffers = 1;
    cfg.verbosity_level = SLOG2_INFO;
    cfg.buffer_config[0].buffer_name = "main";
    cfg.buffer_config[0].num_pages = 4;
    if (slog2_register(&cfg, &log_buf, 0) == -1) {
        fprintf(stderr, "slog2_register failed: %s\n", strerror(errno));
    }
}

static void *calib_loader(void *arg)
{
    (void)arg;
    pthread_mutex_lock(&calib_lock);
    usleep(300000); /* slow storage: control_loop is already waiting for the lock */
    FILE *f = fopen("/data/calib/gain.txt", "r");
    if (f == NULL) {
        slog2f(log_buf, 0, SLOG2_ERROR, "calibration file missing: %s", strerror(errno));
#ifdef HANGWATCH_FIXED
        goto out;
#else
        return NULL; /* BUG: returns while still holding calib_lock */
#endif
    }
    if (fscanf(f, "%d", &calib_gain) != 1) {
        calib_gain = 1;
    }
    fclose(f);
#ifdef HANGWATCH_FIXED
out:
#endif
    pthread_mutex_unlock(&calib_lock);
    return NULL;
}

static void *control_loop(void *arg)
{
    (void)arg;
    unsigned long n = 0;
    usleep(100000); /* calib_loader takes the lock first */
    for (;;) {
        pthread_mutex_lock(&calib_lock);
        int g = calib_gain;
        pthread_mutex_unlock(&calib_lock);
        if (++n % 200 == 0) {
            slog2f(log_buf, 0, SLOG2_INFO, "control_loop alive: %lu cycles, gain %d", n, g);
        }
        usleep(10000);
    }
    return NULL;
}

int main(void)
{
    log_init();
    slog2c(log_buf, 0, SLOG2_INFO, "orphan_demo running (calib_loader, control_loop)");
    pthread_t loader;
    pthread_t ctl;
    /* control_loop first: QNX reuses thread ids, so a thread created after the
     * loader exits could get the loader's tid and silently "own" its mutex. */
    pthread_create(&ctl, NULL, control_loop, NULL);
    pthread_setname_np(ctl, "control_loop");
    pthread_create(&loader, NULL, calib_loader, NULL);
    pthread_setname_np(loader, "calib_loader");
    pthread_detach(loader);
    pthread_join(ctl, NULL);
    return 0;
}
