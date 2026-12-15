/*
 * hw_graph.c - find hang cycles in the wait-for graph.
 *
 * Two graphs are checked every scan:
 *   IPC:   process P -> process Q when a thread of P is SEND- or REPLY-blocked
 *          on Q (MsgSend waiting for MsgReceive / MsgReply).
 *   MUTEX: thread T -> thread U (same process) when T is MUTEX-blocked on a
 *          pthread mutex that U owns.
 * A cycle in either graph is a hang that can never resolve by itself.
 */
#include <string.h>
#include <sys/states.h>

#include "hw.h"

#define NO_NODE (-1)

/* A thread of `pid` waiting in MsgReceive() will take a SEND at once: not a hang. */
static int has_receiver(const struct hw_snapshot *s, pid_t pid)
{
    for (int j = 0; j < s->nthreads; j++) {
        if (s->t[j].pid == pid && s->t[j].state == STATE_RECEIVE) {
            return 1;
        }
    }
    return 0;
}

static int ipc_next(const struct hw_snapshot *s, int i)
{
    const struct hw_thread *t = &s->t[i];
    if ((t->state != STATE_SEND && t->state != STATE_REPLY) || t->blocked_pid == 0) {
        return NO_NODE;
    }
    if (t->state == STATE_SEND && has_receiver(s, t->blocked_pid)) {
        return NO_NODE;
    }
    /* follow to a blocked thread of the target process, if any */
    for (int j = 0; j < s->nthreads; j++) {
        const struct hw_thread *u = &s->t[j];
        if (u->pid == t->blocked_pid && (u->state == STATE_SEND || u->state == STATE_REPLY)) {
            return j;
        }
    }
    return NO_NODE;
}

static int mutex_next(const struct hw_snapshot *s, int i)
{
    const struct hw_thread *t = &s->t[i];
    if (t->state != STATE_MUTEX || t->blocked_tid <= 0) {
        return NO_NODE;
    }
    for (int j = 0; j < s->nthreads; j++) {
        if (s->t[j].pid == t->pid && s->t[j].tid == t->blocked_tid) {
            return s->t[j].state == STATE_MUTEX ? j : NO_NODE;
        }
    }
    return NO_NODE;
}

static int same_cycle(const struct hw_cycle *a, const struct hw_cycle *b)
{
    if (a->kind != b->kind || a->n != b->n) {
        return 0;
    }
    for (int i = 0; i < a->n; i++) {
        int found = 0;
        for (int j = 0; j < b->n && !found; j++) {
            found = a->pid[i] == b->pid[j] && a->tid[i] == b->tid[j];
        }
        if (!found) {
            return 0;
        }
    }
    return 1;
}

static int already_listed(const struct hw_snapshot *s, const struct hw_cycle *c)
{
    for (int k = 0; k < s->ncycles; k++) {
        if (same_cycle(&s->c[k], c)) {
            return 1;
        }
    }
    return 0;
}

static uint32_t seen_before(const struct hw_snapshot *prev, const struct hw_cycle *c)
{
    if (prev == NULL) {
        return 0;
    }
    for (int k = 0; k < prev->ncycles; k++) {
        if (same_cycle(&prev->c[k], c)) {
            return prev->c[k].seen;
        }
    }
    return 0;
}

/* Walk from `start` (Floyd-free: bounded by HW_MAX_MEMBERS); record a cycle that returns to start. */
static void walk(struct hw_snapshot *s, const struct hw_snapshot *prev, int start,
                 enum hw_kind kind)
{
    struct hw_cycle c;
    memset(&c, 0, sizeof c);
    c.kind = kind;
    int cur = start;
    while (c.n < HW_MAX_MEMBERS) {
        c.pid[c.n] = s->t[cur].pid;
        c.tid[c.n] = s->t[cur].tid;
        c.n++;
        cur = kind == HW_KIND_IPC ? ipc_next(s, cur) : mutex_next(s, cur);
        if (cur == NO_NODE) {
            return;
        }
        if (cur == start) {
            break;
        }
    }
    if (cur != start || c.n < 2 || already_listed(s, &c) || s->ncycles >= HW_MAX_CYCLES) {
        return;
    }
    c.seen = seen_before(prev, &c) + 1;
    s->c[s->ncycles++] = c;
}

void hw_find_cycles(struct hw_snapshot *snap, const struct hw_snapshot *prev)
{
    snap->ncycles = 0;
    for (int i = 0; i < snap->nthreads; i++) {
        uint8_t st = snap->t[i].state;
        if (st == STATE_SEND || st == STATE_REPLY) {
            walk(snap, prev, i, HW_KIND_IPC);
        } else if (st == STATE_MUTEX) {
            walk(snap, prev, i, HW_KIND_MUTEX);
        }
    }
}
