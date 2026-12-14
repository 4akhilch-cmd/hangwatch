#!/bin/sh
# Runs on the QNX target: triggers both demo bugs in the background.
D=$(dirname "$0")
rm -f /tmp/lens_a.chan /tmp/lens_b.chan
"$D/deadlock_demo" a &
"$D/deadlock_demo" b &
"$D/hog_demo" ${1:-5} &
echo "QNX Lens demo bugs started: deadlock_demo a/b, hog_demo (hog in ${1:-5}s)"
