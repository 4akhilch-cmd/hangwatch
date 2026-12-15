#!/bin/bash
# Run a command while holding the shared QNX target lock (~/target.lock), so two
# people (or agents) capturing on the same QEMU target don't kill each other's demos.
#   target/locked.sh target/run_demo.sh orphan incident_orphan
until mkdir "$HOME/target.lock" 2>/dev/null; do sleep 5; done
trap 'rmdir "$HOME/target.lock"' EXIT
"$@"
