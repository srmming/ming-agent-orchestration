#!/usr/bin/env bash
# ming-agent-orchestration installer.
#   ./install.sh project <project-dir> [profile-name]   copy the playbooks into a project (default profile name: ming)
#   ./install.sh skill                                  install the ui-tester skill for Claude Code and Codex
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

case "${1:-}" in
  project)
    project="${2:?usage: ./install.sh project <project-dir> [profile-name]}"
    name="${3:-ming}"
    git -C "$project" rev-parse --show-toplevel >/dev/null 2>&1 || { echo "$project is not a git repository" >&2; exit 1; }
    dest="$project/.paseo/plugins/playbooks/profiles/$name"
    mkdir -p "$dest"
    cp -R "$here/playbooks/." "$dest/"
    cp "$here/skills/ui-tester/scripts/make_report.py" "$dest/scripts/make_report.py"
    chmod +x "$dest/scripts/"*
    echo "Installed into $dest"
    echo
    echo "Next:"
    echo "  1. Commit and push it in the project (isolated runs read the playbooks from origin):"
    echo "       git -C \"$project\" add .paseo/plugins/playbooks/profiles/$name && git -C \"$project\" commit -m 'Add ming-agent-orchestration' && git -C \"$project\" push"
    echo "  2. In Paseo, open the project's Playbooks screen > Profiles, and turn on \"$name\"."
    echo "  3. Talk to the lead in the Sidekick column. Say \"start\" / \"开始做\" when you want it built."
    ;;
  skill)
    for root in "$HOME/.claude/skills" "$HOME/.codex/skills"; do
      if [ -d "$(dirname "$root")" ]; then
        mkdir -p "$root"
        rm -rf "$root/ui-tester"
        cp -R "$here/skills/ui-tester" "$root/ui-tester"
        echo "Installed ui-tester into $root/ui-tester"
      fi
    done
    ;;
  *)
    sed -n '2,4p' "$0"
    exit 2
    ;;
esac
