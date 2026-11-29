#!/usr/bin/env bash
# Merges the PR: squash if the repository allows it, otherwise a merge commit.
set -euo pipefail
cd "${PLAYBOOK_WORKSPACE:?PLAYBOOK_WORKSPACE is not set}"
pr="${PLAYBOOK_INPUT_PR_NUMBER:?pr_number is not set}"
if ! gh pr merge "$pr" --squash >&2; then
  gh pr merge "$pr" --merge >&2
fi
url="$(gh pr view "$pr" --json url --jq .url)"
python3 -I -c 'import json,sys; print(json.dumps({"summary": "Merged " + sys.argv[1]}))' "$url"
