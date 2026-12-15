#!/bin/sh
# Runs on the QNX target. Starts hangwatchd (if not running) and the demo bugs.
#   lens_demo.sh bugs  [hog_delay_s]   buggy versions (deadlock, mutex ABBA, CPU hog)
#   lens_demo.sh fixed [hog_delay_s]   corrected builds from fixed/ (same program names)
#   lens_demo.sh inversion|inversion_fixed   priority inversion through message passing (alone on CPU 1)
#   lens_demo.sh hostage|hostage_fixed       stopped server holding client hostage (bug / fix)
#   lens_demo.sh orphan|orphan_fixed         mutex left locked by a thread that exited (bug / fix)
#   lens_demo.sh stop                  stop every demo
D=$(dirname "$0")
[ -x "$D/hangwatchd" ] || D=/system/bin
MODE=${1:-bugs}
slay -f deadlock_demo hog_demo mutex_demo inversion_demo orphan_demo >/dev/null 2>&1
rm -f /tmp/lens_a.chan /tmp/lens_b.chan
[ "$MODE" = "stop" ] && exit 0
[ -e /dev/hangwatch ] || { "$D/hangwatchd" -t 2 & sleep 1; }
if [ "$MODE" = "inversion" ] || [ "$MODE" = "inversion_fixed" ]; then
    B=$D; [ "$MODE" = "inversion_fixed" ] && B=$D/fixed
    "$B/inversion_demo" &
    echo "Hangwatch demo ($MODE) started"; exit 0
fi
if [ "$MODE" = "orphan" ] || [ "$MODE" = "orphan_fixed" ]; then
    B=$D; [ "$MODE" = "orphan_fixed" ] && B=$D/fixed
    "$B/orphan_demo" &
    echo "Hangwatch demo ($MODE) started"; exit 0
fi
if [ "$MODE" = "hostage" ] || [ "$MODE" = "hostage_fixed" ]; then
    B=$D/fixed
    "$B/deadlock_demo" a &
    "$B/deadlock_demo" b &
    if [ "$MODE" = "hostage" ]; then
        sleep 3
        PID_B=$(pidin -p deadlock_demo -F "%a" | tr -d ' ' | grep -E '^[0-9]+$' | sort -u | sed -n '2p')
        [ -n "$PID_B" ] && kill -STOP "$PID_B" >/dev/null 2>&1
    fi
    echo "Hangwatch demo ($MODE) started"; exit 0
fi
B=$D
[ "$MODE" = "fixed" ] && B=$D/fixed
"$B/deadlock_demo" a &
"$B/deadlock_demo" b &
"$B/mutex_demo" &
"$B/hog_demo" ${2:-5} &
echo "Hangwatch demo ($MODE) started"
