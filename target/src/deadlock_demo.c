/*
 * deadlock_demo.c - QNX 8.0 message-passing deadlock, on purpose.
 *
 * Run two instances:   deadlock_demo a &   deadlock_demo b &
 *
 * Each instance creates a channel (ChannelCreate), publishes its pid/chid in
 * /tmp/lens_<id>.chan, connects to its peer (ConnectAttach) and then MsgSend()s
 * a request to the peer BEFORE it ever calls MsgReceive() on its own channel.
 * Both processes end up SEND-blocked on each other: a circular wait that
 * `pidin` shows as two threads in state SEND, each blocked on the other's pid.
 * QNX Lens detects that cycle in the wait-for graph.
 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <pthread.h>
#include <sys/neutrino.h>
#include <sys/slog2.h>

static slog2_buffer_t log_buf;

/* Build with -DHANGWATCH_FIXED for the corrected version used by 'hangwatch verify'. */

static void log_init(const char *set_name)
{
    slog2_buffer_set_config_t cfg;
    memset(&cfg, 0, sizeof cfg);
    cfg.buffer_set_name = set_name;
    cfg.num_buffers = 1;
    cfg.verbosity_level = SLOG2_INFO;
    cfg.buffer_config[0].buffer_name = "main";
    cfg.buffer_config[0].num_pages = 4;
    if (slog2_register(&cfg, &log_buf, 0) == -1) {
        fprintf(stderr, "slog2_register failed: %s\n", strerror(errno));
    }
}

static int publish_channel(const char *id, int chid)
{
    char path[64];
    snprintf(path, sizeof path, "/tmp/lens_%s.chan", id);
    FILE *f = fopen(path, "w");
    if (f == NULL) {
        return -1;
    }
    fprintf(f, "%d %d\n", (int)getpid(), chid);
    fclose(f);
    return 0;
}

static int connect_peer(const char *peer_id)
{
    char path[64];
    snprintf(path, sizeof path, "/tmp/lens_%s.chan", peer_id);
    for (;;) {
        int pid = 0;
        int chid = 0;
        FILE *f = fopen(path, "r");
        if (f != NULL) {
            int n = fscanf(f, "%d %d", &pid, &chid);
            fclose(f);
            if (n == 2) {
                int coid = ConnectAttach(0, pid, chid, _NTO_SIDE_CHANNEL, 0);
                if (coid != -1) {
                    slog2f(log_buf, 0, SLOG2_INFO, "connected to peer %s (pid %d chid %d)",
                           peer_id, pid, chid);
                    return coid;
                }
            }
        }
        slog2f(log_buf, 0, SLOG2_INFO, "waiting for peer %s", peer_id);
        sleep(1);
    }
}

#ifdef HANGWATCH_FIXED
static int g_chid;

static void *serve(void *arg)
{
    (void)arg;
    pthread_setname_np(pthread_self(), "ipc_server");
    for (;;) {
        char msg[32];
        rcvid_t rcvid = MsgReceive(g_chid, msg, sizeof msg, NULL);
        if (rcvid > 0) {
            MsgReply(rcvid, EOK, "OK", 3);
        }
    }
    return NULL;
}
#endif

int main(int argc, char **argv)
{
    const char *me = (argc > 1) ? argv[1] : "a";
    const char *peer = (strcmp(me, "a") == 0) ? "b" : "a";
    char set_name[32];
    snprintf(set_name, sizeof set_name, "lens_ipc_%s", me);
    log_init(set_name);
    pthread_setname_np(pthread_self(), "ipc_main");

    int chid = ChannelCreate(0);
    if (chid == -1 || publish_channel(me, chid) == -1) {
        slog2f(log_buf, 0, SLOG2_ERROR, "setup failed: %s", strerror(errno));
        return EXIT_FAILURE;
    }
#ifdef HANGWATCH_FIXED
    /* FIX: serve our channel from a dedicated thread before sending anything. */
    g_chid = chid;
    pthread_t server;
    pthread_create(&server, NULL, serve, NULL);
#endif
    int coid = connect_peer(peer);
    sleep(2); /* let both sides connect so the cycle is deterministic */
#ifdef HANGWATCH_FIXED
    for (;;) {
        char req[] = "STATUS?";
        char rep[32];
        if (MsgSend(coid, req, sizeof req, rep, sizeof rep) == -1) {
            slog2f(log_buf, 0, SLOG2_ERROR, "MsgSend failed: %s", strerror(errno));
        }
        sleep(1);
    }
#endif

    /* BUG (intentional): send to the peer before serving our own channel. */
    slog2f(log_buf, 0, SLOG2_WARNING, "MsgSend to peer %s before MsgReceive on chid %d", peer, chid);
    char request[] = "STATUS?";
    char reply[32];
    if (MsgSend(coid, request, sizeof request, reply, sizeof reply) == -1) {
        slog2f(log_buf, 0, SLOG2_ERROR, "MsgSend failed: %s", strerror(errno));
        return EXIT_FAILURE;
    }

    /* Never reached while the peer does the same thing. */
    for (;;) {
        char msg[32];
        rcvid_t rcvid = MsgReceive(chid, msg, sizeof msg, NULL);
        if (rcvid > 0) {
            MsgReply(rcvid, EOK, "OK", 3);
        }
    }
}
