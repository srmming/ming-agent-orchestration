# ming-agent-orchestration

[English](README.md) | 简体中文

一个跑在 [Paseo](https://paseo.sh) 上的多模型开发团队：负责人陪你聊天构思，你没说「开始做」就只记录不动手；复杂任务由两个模型同时规划；Codex 写代码；做完先减负；Codex 在单独窗口审核；界面测试员像真用户一样操作界面；最后提 PR、等 CI 检查、合并。

> **状态：设计草稿。** 现在仓库里只有流程图，playbook、角色和技能接下来再写。

可交互的流程图（中英切换）：[`docs/flowchart.html`](docs/flowchart.html)

## 一、做功能（主流程）

```mermaid
flowchart TD
  classDef you fill:#fde2e2,stroke:#d33,color:#000
  classDef claude fill:#f3e8dc,stroke:#b07a43,color:#000
  classDef codex fill:#e3eefc,stroke:#3b78d8,color:#000
  classDef devin fill:#e6f5ea,stroke:#3a9a55,color:#000
  classDef script fill:#eeeeee,stroke:#888,color:#000

  chat["负责人：陪你聊、一起构思<br/>只记录成任务卡，不动手"]:::claude
  start{"你说「开始做」？"}:::you
  chat --> start
  start -- 没说 --> chat
  start -- 说了 --> kind{"复杂任务？"}

  kind -- 是 --> planA["规划 A<br/>Opus 5.5 · 中 · 只读"]:::claude
  kind -- 是 --> planB["规划 B<br/>Gemini 4 Neon · 中 · 只读"]:::devin
  planA --> merge["负责人对比两份方案<br/>合成一份"]:::claude
  planB --> merge
  merge --> sure{"有拿不准的？"}
  sure -- 有 --> askYou["停下问你"]:::you
  askYou --> merge
  sure -- 没有 --> split
  kind -- 否 --> split["拆成几个任务<br/>每个任务一个分支 + 独立工作副本"]:::claude

  split --> be["后端开发<br/>Codex GPT-6.2 Sol · 高 · 快速"]:::codex
  split --> fe["界面开发<br/>Opus 5.5 · 中"]:::claude
  be --> slim
  fe --> slim["减负：看哪些代码能删<br/>Opus 5.5 · 中"]:::claude

  slim --> review["审核（单独窗口）<br/>Codex GPT-6.2 Sol · 高 · 快速 · 只读"]:::codex
  slim --> uitest["界面测试员：像用户一样点每个界面<br/>GPT-6.1 Terra · 高 · 快速<br/>问题截图标注 → HTML 报告"]:::codex
  review -- "不过（最多 2 轮）" --> split
  uitest -- "严重问题（最多 2 轮）" --> split
  review --> pr
  uitest --> pr["提 PR"]:::script
  review -. "2 轮还不过" .-> stuck["停下问你"]:::you

  pr --> ci["等 CI 检查<br/>脚本每 2 分钟看一次"]:::script
  ci -- 检查不过 --> fix["开发修 CI<br/>Codex GPT-6.2 Sol"]:::codex
  fix --> ci
  ci -- 通过 --> mergeGate{"合并方式"}
  mergeGate -- 全自动 --> auto["自动合并"]:::script
  mergeGate -- 半自动 --> youMerge["你点合并"]:::you
  auto --> done
  youMerge --> done["收尾：更新任务卡、发汇报"]:::claude
```

## 二、快修（短流程）

```mermaid
flowchart LR
  classDef you fill:#fde2e2,stroke:#d33,color:#000
  classDef codex fill:#e3eefc,stroke:#3b78d8,color:#000
  classDef script fill:#eeeeee,stroke:#888,color:#000
  classDef claude fill:#f3e8dc,stroke:#b07a43,color:#000
  q["你说「快修：改什么」"]:::you --> dev["开发<br/>Codex GPT-6.2 Sol · 高 · 快速"]:::codex
  dev --> rev["审核<br/>Codex GPT-6.2 Sol · 只读"]:::codex
  rev -- 不过 --> dev
  rev --> pr2["提 PR → 等检查 → 合并"]:::script
  pr2 --> end2["发汇报"]:::claude
```

颜色：红色 = 等你 · 灰色 = 脚本，不用 AI · 蓝色 = Codex · 米色 = Claude · 绿色 = Gemini（经 Devin）。

## 角色

| 角色 | 模型（Paseo 写法） | 能不能改代码 | 什么时候出场 |
|---|---|---|---|
| 负责人 | `claude/claude-opus-5-5` | 不能 | 一直在；只聊天、记录、调度，你说「开始做」才启动流程 |
| 规划 A | `claude/claude-opus-5-5` · 中 | 不能 | 复杂任务 |
| 规划 B | `devin/gemini-4-neon-high` · 中 | 不能 | 复杂任务，和 A 同时、互相不看 |
| 后端开发 | `codex/gpt-6.2-sol` · 高 · 快速 | 能 | 每个后端任务；修 CI |
| 界面开发 | `claude/claude-opus-5-5` · 中 | 能 | 每个界面任务 |
| 减负 | `claude/claude-opus-5-5` · 中 | 能（只删不加） | 全部开发做完后 |
| 审核 | `codex/gpt-6.2-sol` · 高 · 快速 | 不能 | 减负之后，单独窗口 |
| 界面测试员 | `codex/gpt-6.1-terra` · 高 · 快速 | 不能 | 改了界面才跑，和审核同时 |
| 提 PR / 等检查 | 脚本 | — | 不用 AI |

「快速」就是 Codex 的 `service_tier: priority`。

## 打算的结构

- `playbooks/`：一份 [Paseo Playbooks](https://github.com/lerenn/paseo-playbooks) 配置（流程、角色、模型分档、负责人规矩）。复制到项目的 `.paseo/plugins/playbooks/profiles/ming/` 就能用。
- `skills/ui-tester/`：界面测试员单独做成一个技能，不走流程也能直接叫它。

## 许可

[MIT](LICENSE)
