# ming-agent-orchestration

English | [简体中文](README.zh-CN.md)

Two agent skills that turn a [Paseo](https://paseo.sh) conversation into a multi-model development team: a lead that talks with you and only records ideas until you say **"start"**, two models planning in parallel for complex work, Codex developers, a code-slimming pass, an independent Codex reviewer, a UI tester that uses the app like a real person, and a PR flow that waits for CI.

> **Status: first version.** The scripts are tested; the whole flow has not yet run end to end on a real project.

Interactive flowchart (both languages): [`docs/flowchart.html`](docs/flowchart.html)

## 1. Build a feature (main flow)

```mermaid
flowchart TD
  classDef you fill:#fde2e2,stroke:#d33,color:#000
  classDef claude fill:#f3e8dc,stroke:#b07a43,color:#000
  classDef codex fill:#e3eefc,stroke:#3b78d8,color:#000
  classDef devin fill:#e6f5ea,stroke:#3a9a55,color:#000
  classDef script fill:#eeeeee,stroke:#888,color:#000

  chat["Lead: talks and brainstorms with you<br/>only records task cards, never builds"]:::claude
  start{"You said &quot;start&quot;?"}:::you
  chat --> start
  start -- no --> chat
  start -- yes --> kind{"Complex task?"}

  kind -- yes --> planA["Planner A<br/>Opus 5.5 · medium · read-only"]:::claude
  kind -- yes --> planB["Planner B<br/>Gemini 4 Neon · medium · read-only"]:::devin
  planA --> merge["Lead compares both plans<br/>and merges them into one"]:::claude
  planB --> merge
  merge --> sure{"Anything unclear?"}
  sure -- yes --> askYou["Stop and ask you"]:::you
  askYou --> merge
  sure -- no --> split
  kind -- no --> split["Split into tasks<br/>one branch + worktree each"]:::claude

  split --> be["Backend developers, in parallel<br/>Codex GPT-6.2 Sol · high · fast"]:::codex
  be --> mb["Merge backend branches"]:::claude
  mb --> fe["UI developers, in parallel, on top of the backend<br/>Opus 5.5 · medium"]:::claude
  fe --> mu["Merge UI branches"]:::claude
  mu --> slim["Slimmer: what code can be removed<br/>Opus 5.5 · medium"]:::claude

  slim --> review["Reviewer (own window)<br/>Codex GPT-6.2 Sol · high · fast · read-only"]:::codex
  slim -- "UI changed" --> uitest["UI tester: user tasks + every screen, 3-second user view<br/>GPT-6.1 Terra · high · fast<br/>PASS / SERIOUS / INCOMPLETE → HTML report"]:::codex
  review -- "fail (max 2 rounds)" --> fixf["Fix the findings<br/>Codex GPT-6.2 Sol"]:::codex
  uitest -- "serious issue (max 2 rounds)" --> fixf
  fixf --> review
  fixf --> uitest
  review -- PASS --> ready["Review passed and UI test passed, approved or skipped"]:::claude
  uitest -- PASS --> ready
  uitest -- "INCOMPLETE or missing verdict" --> uiDecision["Ask you to re-test or approve shipping"]:::you
  uiDecision -- "re-test" --> uitest
  uiDecision -- "approved" --> ready
  ready --> pr["Open PR"]:::script
  review -. "still failing after 2" .-> stuck["Stop and ask you"]:::you

  pr --> ci["Wait for CI checks<br/>polled every 2 min"]:::script
  ci -- failed --> fix["Developer fixes CI<br/>Codex GPT-6.2 Sol"]:::codex
  fix --> ci
  ci -- passed --> mergeGate{"Merge mode"}
  mergeGate -- full auto --> auto["Auto-merge"]:::script
  mergeGate -- semi auto --> youMerge["You click merge"]:::you
  auto --> done
  youMerge --> done["Wrap-up: update task card, send report"]:::claude
```

## 2. Quick fix (short flow)

Quick fixes run code review and CI without a UI tester.

```mermaid
flowchart LR
  classDef you fill:#fde2e2,stroke:#d33,color:#000
  classDef codex fill:#e3eefc,stroke:#3b78d8,color:#000
  classDef script fill:#eeeeee,stroke:#888,color:#000
  classDef claude fill:#f3e8dc,stroke:#b07a43,color:#000
  q["You: &quot;quick fix: …&quot;"]:::you --> dev["Developer<br/>Codex GPT-6.2 Sol · high · fast"]:::codex
  dev --> rev["Reviewer<br/>Codex GPT-6.2 Sol · read-only"]:::codex
  rev -- fail --> dev
  rev --> pr2["Open PR → wait for CI → merge"]:::script
  pr2 --> end2["Send report"]:::claude
```

Colors: red = waits for you · grey = script, no AI · blue = Codex · beige = Claude · green = Gemini (via Devin).

## Roles

| Role | Model (Paseo provider/model) | Edits code | When |
|---|---|---|---|
| Lead | your conversation (the skill) | no | Always on. Talks, records, dispatches. Builds only when you say "start" |
| Planner A | `claude/claude-opus-5-5` · medium | no | Complex tasks |
| Planner B | `devin/gemini-4-neon-high` · medium | no | Complex tasks, in parallel with A, blind to each other |
| Backend developer | `codex/gpt-6.2-sol` · high · fast | yes | Every backend task; fixing CI |
| UI developer | `claude/claude-opus-5-5` · medium | yes | Every UI task |
| Slimmer | `claude/claude-opus-5-5` · medium | yes (delete only) | After all development |
| Reviewer | `codex/gpt-6.2-sol` · high · fast | no | After slimming, own window |
| UI tester | `codex/gpt-6.1-terra` · high · fast | no | When the UI changed, in parallel with review |
| PR / CI wait / merge | script | — | No AI. The merge script re-checks CI and refuses unless green |

"Fast" is Codex's `service_tier: priority`.

## What is inside

| Path | What it is |
|---|---|
| `skills/ming-orchestration/SKILL.md` | The lead: talk first, the two flows, how to dispatch Paseo agents |
| `skills/ming-orchestration/references/models.md` | Exact `create_agent` settings per role. Change a model here once |
| `skills/ming-orchestration/references/roles/` | The brief each agent gets as its system prompt |
| `skills/ming-orchestration/scripts/` | `open-pr.sh`, `wait-ci.sh`, `merge-pr.sh`: first line is the verdict |
| `skills/quick-fix/` | Quick fix as its own skill: Codex fixes, Codex reviews, PR, CI, merge |
| `skills/ui-tester/` | The UI tester as a standalone skill: permission preflight, newcomer tasks, a 3-second user view per screen, and `make_report.py` (self-contained annotated HTML report; computes PASS, SERIOUS or INCOMPLETE) |
| `docs/flowchart.html` | The flowchart, English / 简体中文 |

## Install

Requirements: [Paseo](https://paseo.sh) with the `claude`, `codex` and `devin` providers signed in, `gh` signed in, Python 3.9+.

```bash
git clone https://github.com/srmming/ming-agent-orchestration
cd ming-agent-orchestration
./install.sh   # installs the three skills into ~/.claude/skills and ~/.codex/skills
```

Skills are installed for your user, so every project on this machine can use them; nothing is copied into projects. On another machine, clone and run `./install.sh` there. To update, `git pull` and run `./install.sh` again.

## Use

In an agent conversation running inside Paseo (so it has Paseo's tools), in your project:

- Say **"lead mode"** (or 负责人模式 / 用 ming 编排). Brainstorm freely: the lead records tasks and does not build.
- Say **"start"** (or 开始做) to build. It picks the simple or complex feature flow and tells you which.
- Say **"quick fix: …"** (or 快修：…), or type `/quick-fix`, for a small change. It works with or without lead mode.
- It stops and asks you when a required UI test is incomplete, a fix loop fails twice, a merge is refused, or another decision needs your input.
- **UI tester on its own**: in any Claude Code or Codex session, ask "test every screen of this app like a user" (or 像用户一样点一遍). The report lands in `~/ui-test-reports/`.

## Known limits

- The lead follows the skill's rules; no plugin enforces the order of steps. The scripts are the hard checks: no PR without commits, no merge unless every CI check is green.
- Parallel work is per task: each task gets its own worktree and branch, then an integrator merges them. UI tasks start after the backend branches are merged.
- Real-window macOS testing requires Screen Recording and Accessibility permission. Xcode UI automation may provide scripted access. A UI test with incomplete interaction coverage or a missing or unreadable verdict goes to you for a re-test or explicit approval to ship.
- A repository rule that requires human approval stops the merge; the lead tells you.

## License

[MIT](LICENSE)
