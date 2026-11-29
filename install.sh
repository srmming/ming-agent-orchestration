#!/usr/bin/env bash
# Install the three skills (ming-orchestration, quick-fix, ui-tester) for Claude Code and Codex.
# Usage: ./install.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
installed=0
for root in "$HOME/.claude/skills" "$HOME/.codex/skills"; do
  [ -d "$(dirname "$root")" ] || continue
  mkdir -p "$root"
  for skill in ming-orchestration quick-fix ui-tester; do
    rm -rf "${root:?}/$skill"
    cp -R "$here/skills/$skill" "$root/$skill"
    chmod +x "$root/$skill/scripts/"* 2>/dev/null || true
    echo "Installed $skill into $root/$skill"
    installed=1
  done
done
[ "$installed" = 1 ] || { echo "Neither ~/.claude nor ~/.codex exists: install Claude Code or Codex first." >&2; exit 1; }
