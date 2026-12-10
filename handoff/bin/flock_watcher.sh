#!/usr/bin/env bash
# Single-instance server blocking-wait wrapper using flock.
# Prevents duplicate runaway watcher leaks when subagents reconnect after SSH drops.
#
# Usage:
#   bash handoff/bin/flock_watcher.sh <lock_file> <command...>
set -euo pipefail

LOCK="${1:?lock file required}"
shift
[ $# -gt 0 ] || { echo "FAILED: watcher command required" >&2; exit 2; }

mkdir -p "$(dirname "$LOCK")"
exec 9>"$LOCK"
if command -v flock >/dev/null 2>&1; then
  if ! flock -n 9; then
    echo "WATCH_ALREADY_RUNNING lock=$LOCK"
    exit 0
  fi
fi
echo "$$ $(date -u +%Y-%m-%dT%H:%M:%SZ)" >&9
exec "$@"
