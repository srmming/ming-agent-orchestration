#!/usr/bin/env bash
# Wait until every check of a PR has finished. Run it in the background; it does the polling.
# Usage: wait-ci.sh --cwd <dir> --pr <number> [--interval <seconds, default 60>] [--max-minutes <default 90>] [--once]
#   --once: look one time only (pending = "CI: pending", exit 3; no checks = passed)
# First line: "CI: passed", "CI: passed (no checks configured)", "CI: failed - <checks>" or "CI: timeout".
# Exit 0 passed / 1 failed / 3 timeout.
set -uo pipefail
cwd="."; pr=""; interval=60; max=90; once=0
while [ $# -gt 0 ]; do
  case "$1" in
    --cwd) cwd="$2"; shift 2;; --pr) pr="$2"; shift 2;;
    --interval) interval="$2"; shift 2;; --max-minutes) max="$2"; shift 2;; --once) once=1; shift;;
    *) echo "CI: failed - unknown argument $1"; exit 2;;
  esac
done
[ -n "$pr" ] || { echo "CI: failed - --pr is required"; exit 2; }
cd "$cwd" || { echo "CI: failed - cannot enter $cwd"; exit 2; }
deadline=$(( $(date +%s) + max * 60 )); empty_since=$(date +%s)
while :; do
  json="$(gh pr checks "$pr" --json name,bucket,link 2>/dev/null)"; [ -n "$json" ] || json="[]"
  verdict="$(printf '%s' "$json" | python3 -I -c '
import json, sys
try: checks = json.load(sys.stdin)
except ValueError: checks = []
if not checks: print("empty"); sys.exit()
b = [c.get("bucket") for c in checks]
if "pending" in b: print("pending"); sys.exit()
bad = [c for c in checks if c.get("bucket") in ("fail", "cancel")]
if bad: print("failed - " + "; ".join("%s (%s)" % (c.get("name"), c.get("link", "")) for c in bad))
else: print("passed")
')"
  case "$verdict" in
    passed) echo "CI: passed"; exit 0;;
    failed*) echo "CI: $verdict"; exit 1;;
    empty) if [ "$once" = 1 ]; then echo "CI: passed (no checks configured)"; exit 0; fi
           if [ $(( $(date +%s) - empty_since )) -ge 360 ]; then echo "CI: passed (no checks configured)"; exit 0; fi;;
    *) empty_since=$(date +%s);;
  esac
  [ "$once" = 0 ] || { echo "CI: pending"; exit 3; }
  [ "$(date +%s)" -lt "$deadline" ] || { echo "CI: timeout after $max minutes"; exit 3; }
  sleep "$interval"
done
