#!/usr/bin/env bash
# One look at the PR's checks. Exit 75 = not finished yet (the plugin polls again).
# Last line: {"outcome": "passed"|"failed", ...}. No checks at all after ~6 minutes counts as passed.
set -uo pipefail
cd "${PLAYBOOK_WORKSPACE:?PLAYBOOK_WORKSPACE is not set}"
pr="${PLAYBOOK_INPUT_PR_NUMBER:?pr_number is not set}"
json="$(gh pr checks "$pr" --json name,bucket,link 2>/dev/null)"
[ -n "$json" ] || json="[]"

printf '%s' "$json" | python3 -I -c '
import json, os, sys
try:
    checks = json.load(sys.stdin)
except ValueError:
    checks = []
attempt_check = int(os.environ.get("PLAYBOOK_CHECK", "1"))
if not checks:
    if attempt_check < 4:
        sys.exit(75)
    print(json.dumps({"outcome": "passed", "summary": "No CI checks are configured on this PR."}))
    sys.exit(0)
buckets = [c.get("bucket") for c in checks]
if "pending" in buckets:
    sys.exit(75)
bad = [c for c in checks if c.get("bucket") in ("fail", "cancel")]
if bad:
    lines = "; ".join("%s (%s)" % (c.get("name"), c.get("link", "")) for c in bad)
    print(json.dumps({"outcome": "failed", "summary": "Failing checks: " + lines}))
else:
    print(json.dumps({"outcome": "passed", "summary": f"{len(checks)} checks passed."}))
'
