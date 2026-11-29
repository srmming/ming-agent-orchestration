#!/usr/bin/env bash
# Merge a PR, but only if all its checks have passed (re-checked here, not taken on trust).
# Usage: merge-pr.sh --cwd <dir> --pr <number>
# First line: "MERGE: done <url>" or "MERGE: refused - <reason>". Exit 0 / 1.
set -uo pipefail
cwd="."; pr=""
while [ $# -gt 0 ]; do
  case "$1" in --cwd) cwd="$2"; shift 2;; --pr) pr="$2"; shift 2;; *) echo "MERGE: refused - unknown argument $1"; exit 2;; esac
done
[ -n "$pr" ] || { echo "MERGE: refused - --pr is required"; exit 2; }
cd "$cwd" || { echo "MERGE: refused - cannot enter $cwd"; exit 2; }
here="$(cd "$(dirname "$0")" && pwd)"
ci="$("$here/wait-ci.sh" --cwd . --pr "$pr" --once | head -n 1)"
case "$ci" in "CI: passed"*) ;; *) echo "MERGE: refused - checks not green ($ci)"; exit 1;; esac
if ! out="$(gh pr merge "$pr" --squash 2>&1)"; then
  out="$(gh pr merge "$pr" --merge 2>&1)" || { echo "MERGE: refused - $(printf '%s' "$out" | tail -n 1)"; exit 1; }
fi
echo "MERGE: done $(gh pr view "$pr" --json url --jq .url)"
