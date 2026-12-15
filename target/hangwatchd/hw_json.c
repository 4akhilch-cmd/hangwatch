/*
 * hw_json.c - serialise a snapshot as JSON (schema version 1).
 * Only threads that are blocked, starved or part of a cycle are listed in
 * "threads"; "nthreads" still counts every thread scanned.
 */
#include <stdarg.h>
#include <stdio.h>
#include <sys/states.h>

#include "hw.h"

struct out {
    char  *buf;
    size_t cap;
    size_t len;
};

static void put(struct out *o, const char *fmt, ...)
{
    if (o->len >= o->cap) {
        return;
    }
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(o->buf + o->len, o->cap - o->len, fmt, ap);
    va_end(ap);
    if (n > 0) {
        o->len += (size_t)n;
        if (o->len > o->cap) {
            o->len = o->cap;
        }
    }
}

/* Copy a name into a JSON string body, escaping quotes, backslashes and control bytes. */
static const char *esc(const char *in, char *out, size_t cap)
{
    size_t n = 0;
    for (; *in != '\0' && n + 7 < cap; in++) {
        unsigned char ch = (unsigned char)*in;
        if (ch == '"' || ch == '\\') {
            out[n++] = '\\';
            out[n++] = (char)ch;
        } else if (ch < 0x20) {
            n += (size_t)snprintf(out + n, cap - n, "\\u%04x", ch);
        } else {
            out[n++] = (char)ch;
        }
    }
    out[n] = '\0';
    return out;
}

static const char *state_name(uint8_t st)
{
    switch (st) {
    case STATE_RUNNING: return "RUNNING";
    case STATE_READY:   return "READY";
    case STATE_SEND:    return "SEND";
    case STATE_RECEIVE: return "RECEIVE";
    case STATE_REPLY:   return "REPLY";
    case STATE_MUTEX:   return "MUTEX";
    case STATE_CONDVAR: return "CONDVAR";
    case STATE_JOIN:    return "JOIN";
    case STATE_SEM:     return "SEM";
    case STATE_NANOSLEEP: return "NANOSLEEP";
    default:            return "OTHER";
    }
}

static char policy_char(uint8_t p)
{
    switch (p) {
    case 1:  return 'f';   /* SCHED_FIFO */
    case 2:  return 'r';   /* SCHED_RR */
    case 4:  return 's';   /* SCHED_SPORADIC */
    default: return 'o';
    }
}

static int interesting(const struct hw_thread *t)
{
    return t->state == STATE_SEND || t->state == STATE_REPLY || t->state == STATE_MUTEX ||
           t->state == STATE_JOIN || t->ready_scans > 0;
}

/* For a MUTEX-blocked thread: does the owner thread still exist in its process? */
static int owner_alive(const struct hw_snapshot *s, const struct hw_thread *t)
{
    if (t->state != STATE_MUTEX || t->blocked_tid <= 0) {
        return 1;
    }
    for (int j = 0; j < s->nthreads; j++) {
        if (s->t[j].pid == t->pid && s->t[j].tid == t->blocked_tid) {
            return 1;
        }
    }
    return 0;
}

static void put_thread(struct out *o, const struct hw_thread *t, int first, int alive)
{
    char proc[2 * HW_NAME_LEN + 8];
    char name[2 * HW_NAME_LEN + 8];
    char obj[2 * HW_NAME_LEN + 8];
    put(o, "%s\n  {\"pid\": %d, \"tid\": %d, \"proc\": \"%s\", \"thread\": \"%s\", "
           "\"prio\": %u, \"policy\": \"%c\", \"state\": \"%s\", "
           "\"blocked_pid\": %d, \"blocked_tid\": %d, \"mutex_owner_tid\": %d, "
           "\"sync\": \"%#llx\", \"sync_obj\": \"%s\", \"sync_off\": \"%#llx\", "
           "\"owner_alive\": %s, \"blocked_ms\": %llu, \"ready_scans\": %u}",
        first ? "" : ",", (int)t->pid, t->tid, esc(t->proc, proc, sizeof proc),
        esc(t->name, name, sizeof name), t->prio,
        policy_char(t->policy), state_name(t->state), (int)t->blocked_pid,
        t->blocked_tid, t->state == STATE_MUTEX ? t->blocked_tid : 0, (unsigned long long)t->sync_addr,
        esc(t->sync_obj, obj, sizeof obj), (unsigned long long)t->sync_off,
        alive ? "true" : "false",
        (unsigned long long)t->blocked_ms, t->ready_scans);
}

static void put_cycle(struct out *o, const struct hw_cycle *c, int first)
{
    put(o, "%s\n  {\"kind\": \"%s\", \"seen\": %u, \"members\": [", first ? "" : ",",
        c->kind == HW_KIND_IPC ? "ipc" : "mutex", c->seen);
    for (int i = 0; i < c->n; i++) {
        put(o, "%s[%d, %d]", i ? ", " : "", (int)c->pid[i], c->tid[i]);
    }
    put(o, "]}");
}

size_t hw_to_json(const struct hw_snapshot *s, char *buf, size_t cap, const char *trace)
{
    struct out o = { buf, cap > 0 ? cap - 1 : 0, 0 };
    put(&o, "{\"hangwatchd\": 1, \"uptime_ms\": %llu, \"ncpus\": %d, \"nthreads\": %d,\n"
            "\"threads\": [", (unsigned long long)s->uptime_ms, s->ncpus, s->nthreads);
    int first = 1;
    for (int i = 0; i < s->nthreads; i++) {
        if (interesting(&s->t[i])) {
            put_thread(&o, &s->t[i], first, owner_alive(s, &s->t[i]));
            first = 0;
        }
    }
    put(&o, "],\n\"cycles\": [");
    for (int k = 0; k < s->ncycles; k++) {
        put_cycle(&o, &s->c[k], k == 0);
    }
    put(&o, "],\n\"trace\": \"%s\"}\n", trace ? trace : "");
    if (cap > 0) {
        buf[o.len] = '\0';
    }
    return o.len;
}
