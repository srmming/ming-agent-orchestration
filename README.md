# ming-agent-orchestration

English | [简体中文](README.zh-CN.md)

A multi-model development team for [Paseo](https://paseo.sh): a lead that talks with you and only records ideas until you say **"start"**, two models planning in parallel for complex work, Codex developers, a code-slimming pass, an independent Codex reviewer, a UI tester that uses the app like a real person, and a PR flow that waits for CI.

> **Status: design draft.** This repository currently holds the flowchart only. Playbooks, roles and skills come next.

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

  split --> be["Backend developer<br/>Codex GPT-6.2 Sol · high · fast"]:::codex
  split --> fe["UI developer<br/>Opus 5.5 · medium"]:::claude
  be --> slim
  fe --> slim["Slimmer: what code can be removed<br/>Opus 5.5 · medium"]:::claude

  slim --> review["Reviewer (own window)<br/>Codex GPT-6.2 Sol · high · fast · read-only"]:::codex
  slim --> uitest["UI tester: uses every screen like a user<br/>GPT-6.1 Terra · high · fast<br/>annotated screenshots → HTML report"]:::codex
  review -- "fail (max 2 rounds)" --> split
  uitest -- "serious issue (max 2 rounds)" --> split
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

## Planned layout

- `playbooks/` — a [Paseo Playbooks](https://github.com/lerenn/paseo-playbooks) profile (playbooks, roles, model tiers, lead instructions). Copy it into a project's `.paseo/plugins/playbooks/profiles/ming/`.
- `skills/ui-tester/` — the UI tester as a standalone agent skill, usable on its own outside the flow.

## License

[MIT](LICENSE)
