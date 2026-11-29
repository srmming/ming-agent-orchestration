# ming-agent-orchestration

English | [简体中文](README.zh-CN.md)

A multi-model development team for [Paseo](https://paseo.sh): a lead that talks with you and only records ideas until you say **"start"**, two models planning in parallel for complex work, Codex developers, a code-slimming pass, an independent Codex reviewer, a UI tester that uses the app like a real person, and a PR flow that waits for CI.

> **Status: first version.** Every playbook passes Paseo's validator. It has not yet run end to end on a real project.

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
  slim --> uitest["UI tester: uses every screen like a user<br/>GPT-6.1 Terra · high · fast<br/>annotated screenshots → HTML report"]:::codex
  review -- "fail (max 2 rounds)" --> fixf["Fix the findings<br/>Codex GPT-6.2 Sol"]:::codex
  uitest -- "serious issue (max 2 rounds)" --> fixf
  fixf --> review
  fixf --> uitest
  review --> pr
  uitest --> pr["Open PR"]:::script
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
| Lead | `claude/claude-opus-5-5` | no | Always on. Talks, records, dispatches. Starts a run only when you say "start" |
| Planner A | `claude/claude-opus-5-5` · medium | no | Complex tasks |
| Planner B | `devin/gemini-4-neon-high` · medium | no | Complex tasks, in parallel with A, blind to each other |
| Backend developer | `codex/gpt-6.2-sol` · high · fast | yes | Every backend task; fixing CI |
| UI developer | `claude/claude-opus-5-5` · medium | yes | Every UI task |
| Slimmer | `claude/claude-opus-5-5` · medium | yes (delete only) | After all development |
| Reviewer | `codex/gpt-6.2-sol` · high · fast | no | After slimming, own window |
| UI tester | `codex/gpt-6.1-terra` · high · fast | no | When the UI changed, in parallel with review |
| PR / CI wait | script | — | No AI |

"Fast" is Codex's `service_tier: priority`.

## What is inside

| Path | What it is |
|---|---|
| `playbooks/` | A [Paseo Playbooks](https://github.com/lerenn/paseo-playbooks) profile |
| `playbooks/feature.yaml` | Build a feature (the main flow) |
| `playbooks/quickfix.yaml` | Quick fix |
| `playbooks/deliver.yaml`, `task_backend.yaml`, `task_ui.yaml`, `ship.yaml` | Hidden building blocks used by the two flows |
| `playbooks/roles/` | One folder per role: model tier and instructions |
| `playbooks/defaults/main.yaml` | Model tiers. Change a model here once |
| `playbooks/sidekick/` | The lead: talks with you, records, starts a run only when you say "start" |
| `playbooks/scripts/` | Open PR, wait for CI, merge: scripts, no AI |
| `skills/ui-tester/` | The UI tester as a standalone skill, with `make_report.py` (annotated HTML report) |

## Install

Requirements: [Paseo](https://paseo.sh) ≥ 0.16 with the Playbooks plugin, the `claude`, `codex` and `devin` providers signed in, `gh` signed in, Python 3.

```bash
git clone https://github.com/srmming/ming-agent-orchestration
cd ming-agent-orchestration
./install.sh project /path/to/your/project   # copies playbooks/ to .paseo/plugins/playbooks/profiles/ming/
./install.sh skill                          # installs the ui-tester skill for Claude Code and Codex
```

Then, in your project: commit and push `.paseo/plugins/playbooks/profiles/ming/` (isolated runs read the playbooks from `origin`), and turn on the **ming** profile in Paseo's Playbooks screen › Profiles.

For Codex "fast", put `service_tier = "priority"` in `~/.codex/config.toml`: Paseo Playbooks cannot set it per step.

## Use

- **Talk to the lead** in the Sidekick column of the Playbooks screen. Brainstorm; it records tasks and does not build.
- Say **"start"** (or 开始做) to build. It picks `feature` (with two planners when the work is complex) or `quickfix`.
- Say **"quick fix: …"** (or 快修) for a small change.
- Decisions it cannot make come to you as gates in the Playbooks panel or in the chat.
- **UI tester on its own**: in any Claude Code or Codex session, ask "test every screen of this app like a user" (or 像用户一样点一遍). The report lands in `~/ui-test-reports/`.

## Known limits

- Developers run in parallel only across tasks: each task is its own run with its own worktree, then an integrator merges the branches. UI tasks start after the backend branches are merged.
- Driving a macOS app needs Screen Recording and Accessibility permission, granted once by a human. Without them the UI tester says what it could not test.
- Merging is done by a script after CI passes (`gh pr merge`), so it works without GitHub's auto-merge setting. A repository rule that requires human approval will stop it; the run then fails at the merge step and tells you.

## License

[MIT](LICENSE)
