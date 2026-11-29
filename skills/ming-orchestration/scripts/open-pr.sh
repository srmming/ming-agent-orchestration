#!/usr/bin/env bash
# Push the current branch of <dir> and open (or reuse) a pull request.
# Usage: open-pr.sh --cwd <dir> --base <branch> --title "<title>" [--body "<body>"]
# First line: "PR: <url> #<number>" or "PR: failed - <reason>". Exit 0 / 1.
set -uo pipefail
cwd=""; base="main"; title=""; body=""
while [ $# -gt 0 ]; do
  case "$1" in
    --cwd) cwd="$2"; shift 2;; --base) base="$2"; shift 2;;
    --title) title="$2"; shift 2;; --body) body="$2"; shift 2;;
    *) echo "PR: failed - unknown argument $1"; exit 2;;
  esac
done
fail(){ echo "PR: failed - $1"; exit 1; }
[ -n "$cwd" ] && [ -n "$title" ] || { echo "PR: failed - --cwd and --title are required"; exit 2; }
cd "$cwd" || fail "cannot enter $cwd"
branch="$(git branch --show-current)"; [ -n "$branch" ] || fail "not on a branch"
[ -z "$(git status --porcelain --untracked-files=no)" ] || fail "uncommitted changes in $cwd"
git fetch --quiet origin "$base" 2>/dev/null || fail "cannot fetch origin/$base"
[ -n "$(git rev-list "origin/$base..HEAD")" ] || fail "$branch has no commits ahead of origin/$base"
git push --quiet -u origin "HEAD:refs/heads/$branch" 2>/tmp/open-pr-push.$$ || fail "push failed: $(tail -n 1 /tmp/open-pr-push.$$)"
url="$(gh pr list --head "$branch" --state open --json url --jq '.[0].url // ""' 2>/dev/null)"
if [ -z "$url" ]; then
  url="$(gh pr create --base "$base" --head "$branch" --title "$title" --body "${body:-$title}" 2>&1 | tail -n 1)"
  case "$url" in https://*) ;; *) fail "gh pr create: $url";; esac
fi
number="$(gh pr view "$url" --json number --jq .number)"
echo "PR: $url #$number"
