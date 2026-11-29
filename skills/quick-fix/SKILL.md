---
name: quick-fix
description: >-
  Quick fix on Paseo: one small, clear change goes straight to work without a planning chat. Codex fixes it in its
  own worktree, a separate Codex agent reviews it, then a PR waits for CI and merges. Use when the user says
  "quick fix: …", "快修", "快修：…", "/quick-fix", or asks for a small change to be done right away.
---

# Quick fix

A short flow for one small, clear change (a label, a style, one obvious bug in one place). No brainstorming, no planners: the request is the brief. You dispatch and check; you do **not** edit project files, commit or push yourself.

This skill uses the role briefs, model settings and scripts of the `ming-orchestration` skill, installed next to it:
- briefs: `../ming-orchestration/references/roles/developer.md` and `reviewer.md`
- models: `../ming-orchestration/references/models.md` (Backend developer and Reviewer rows)
- scripts: `../ming-orchestration/scripts/`

Add this line to every agent's `initialPrompt`: "Do not send chat or Slack messages yourself; the lead reports to the human."

You need Paseo's tools (`create_workspace`, `create_agent`, `send_agent_prompt`, `archive_workspace`). If they are missing, tell the user and stop.

## 0. Is it really quick?

If the request is vague, touches several modules, needs a design choice, or could lose data, say so in one line and suggest the `ming-orchestration` lead instead. If the user still wants the quick fix, go on. If one detail is missing (which screen, which wording), ask that one question, then go.

## 1. Workspace

`<base>` = the default branch (`gh repo view --json defaultBranchRef --jq .defaultBranchRef.name`). `<slug>` = a short kebab-case name.

`create_workspace { isolation: "worktree", mode: "branch-off", branchName: "fix/<slug>", baseBranch: "origin/<base>" }`

## 2. Fix

`create_agent` in that workspace: **Developer**, `codex/gpt-6.2-sol`, settings from models.md (thinking high, `service_tier: "priority"`), `settings.systemPrompt` = the developer brief, `initialPrompt` = the request in full (the agent cannot see this conversation) + "Demo data only. Commit when done." Wait for the notification; do not poll.

## 3. Review (a separate agent)

`create_agent` in the same workspace: **Reviewer**, same model and settings, `systemPrompt` = the reviewer brief, `initialPrompt` = the goal + "review the current branch against origin/<base>".

- First line `REVIEW: PASS` → ship.
- `REVIEW: CHANGES` → send the serious findings verbatim to the Developer (`send_agent_prompt`): "fix each at its root cause, then commit"; then ask the Reviewer to review again. **At most 2 rounds**, then stop and ask the user what to do.

## 4. Ship (scripts decide)

Read only the first line of each output.

1. `../ming-orchestration/scripts/open-pr.sh --cwd <workspace path> --base <base> --title "<title>" --body "<what and why>"` → `PR: <url> #<n>`.
2. `../ming-orchestration/scripts/wait-ci.sh --cwd <path> --pr <n>` **in the background**; wait for it.
   - `CI: failed - …` → send the failing checks to the Developer: "read the logs (`gh run view --log-failed`), fix, commit, `git push`". Wait again. At most 3 rounds, then ask the user.
   - `CI: timeout` → tell the user.
3. `../ming-orchestration/scripts/merge-pr.sh --cwd <path> --pr <n>` (merges only if every check is green). If the user asked to merge by hand, ask first.
4. `MERGE: refused - …` → tell the user why. Do not work around it.

## 5. Done

`archive_workspace` the fix workspace after the merge. Tell the user in two or three lines, in their language: what changed, the PR, merged or not, anything left. Follow the user's own reporting rules (for example a chat message) if they have them.
