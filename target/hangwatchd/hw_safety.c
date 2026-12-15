/*
 * hw_safety.c - keep hangwatchd honest and small in privilege.
 *
 * 1. Version guard: the mutex owner is read from the `sync_t.__owner` word of
 *    the blocked process (`__owner & 0xffff` = owner tid). That layout was
 *    verified on QNX 8.0.0 only and is not a public API, so on any other
 *    release the owner read is switched off and only the procfs states are used.
 * 2. Least privilege: once /dev/hangwatch is attached, hangwatchd denies and
 *    locks the abilities it never needs (reboot, uid/gid changes, clock,
 *    interrupts, new path names, ...), so a bug in it cannot
 *    use them. It keeps what reading procfs, logging and spawning tracelogger
 *    need.
 */
#include <stdio.h>
#include <string.h>
#include <sys/procmgr.h>
#include <sys/utsname.h>

#include "hw.h"

int hw_owner_layout_ok = 1;

int hw_version_guard(char *release, size_t cap)
{
    struct utsname u;
    if (uname(&u) != 0) {
        snprintf(release, cap, "unknown");
        hw_owner_layout_ok = 0;
        return 0;
    }
    snprintf(release, cap, "%s", u.release);
    hw_owner_layout_ok = strncmp(u.release, "8.0", 3) == 0;
    return hw_owner_layout_ok;
}

#define DENY (PROCMGR_ADN_ROOT | PROCMGR_ADN_NONROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK)

int hw_drop_abilities(void)
{
    return procmgr_ability(0,
                           DENY | PROCMGR_AID_REBOOT,
                           DENY | PROCMGR_AID_SETUID,
                           DENY | PROCMGR_AID_SETGID,
                           DENY | PROCMGR_AID_SPAWN_SETUID,
                           DENY | PROCMGR_AID_SPAWN_SETGID,
                           DENY | PROCMGR_AID_CLOCKSET,
                           DENY | PROCMGR_AID_CHROOT,
                           DENY | PROCMGR_AID_INTERRUPT,
                           DENY | PROCMGR_AID_PATHSPACE,
                           DENY | PROCMGR_AID_RLIMIT,
                           DENY | PROCMGR_AID_CONFSET,
                           PROCMGR_AID_EOL);
}
