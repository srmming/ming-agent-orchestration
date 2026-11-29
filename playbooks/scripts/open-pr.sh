#!/usr/bin/env bash
# Pushes the run's branch and opens (or reuses) a pull request. Prints the result as JSON on the last line.
set -euo pipefail
cd "${PLAYBOOK_WORKSPACE:?PLAYBOOK_WORKSPACE is not set}"

base="${PLAYBOOK_INPUT_BASE_BRANCH:-main}"
request="${PLAYBOOK_INPUT_REQUEST:-Change}"
branch="$(git branch --show-current)"
[ -n "$branch" ] || { echo "the worktree is not on a branch" >&2; exit 1; }

git fetch --quiet origin "$base" >&2
if [ -z "$(git rev-list "origin/$base..HEAD")" ]; then
  echo "nothing to ship: $branch has no commits ahead of origin/$base" >&2
  exit 1
fi
git push --quiet -u origin "HEAD:refs/heads/$branch" >&2

title="$(printf '%s' "$request" | head -n 1 | cut -c 1-72)"
body="$(printf '%s\n\n---\nOpened by ming-agent-orchestration (run %s).\n' "$request" "${PLAYBOOK_RUN_ID:-?}")"

url="$(gh pr list --head "$branch" --state open --json url --jq '.[0].url // ""')"
if [ -z "$url" ]; then
  url="$(gh pr create --base "$base" --head "$branch" --title "$title" --body "$body" | tail -n 1)"
fi
number="$(gh pr view "$url" --json number --jq .number)"

python3 -I -c 'import json,sys; print(json.dumps({"summary": "PR " + sys.argv[1], "outputs": {"pr_url": sys.argv[1], "pr_number": int(sys.argv[2]), "branch": sys.argv[3]}}))' "$url" "$number" "$branch"
