# ming-agent-orchestration

[English](README.md) | 简体中文

一个跑在 [Paseo](https://paseo.sh) 上的多模型开发团队：负责人陪你聊天构思，你没说「开始做」就只记录不动手；复杂任务由两个模型同时规划；Codex 写代码；做完先减负；Codex 在单独窗口审核；界面测试员像真用户一样操作界面；最后提 PR、等 CI 检查、合并。

> **状态：第一版。** 所有流程都通过了 Paseo 的校验，还没在真实项目上完整跑过一次。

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

  split --> be["后端开发（多个任务并行）<br/>Codex GPT-6.2 Sol · 高 · 快速"]:::codex
  be --> mb["合并后端分支"]:::claude
  mb --> fe["界面开发（多个任务并行，在后端之上）<br/>Opus 5.5 · 中"]:::claude
  fe --> mu["合并界面分支"]:::claude
  mu --> slim["减负：看哪些代码能删<br/>Opus 5.5 · 中"]:::claude

  slim --> review["审核（单独窗口）<br/>Codex GPT-6.2 Sol · 高 · 快速 · 只读"]:::codex
  slim --> uitest["界面测试员：像用户一样点每个界面<br/>GPT-6.1 Terra · 高 · 快速<br/>问题截图标注 → HTML 报告"]:::codex
  review -- "不过（最多 2 轮）" --> fixf["按问题修改<br/>Codex GPT-6.2 Sol"]:::codex
  uitest -- "严重问题（最多 2 轮）" --> fixf
  fixf --> review
  fixf --> uitest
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

## 里面有什么

| 路径 | 是什么 |
|---|---|
| `playbooks/` | 一份 [Paseo Playbooks](https://github.com/lerenn/paseo-playbooks) 配置 |
| `playbooks/feature.yaml` | 做功能（主流程） |
| `playbooks/quickfix.yaml` | 快修 |
| `playbooks/deliver.yaml`、`task_backend.yaml`、`task_ui.yaml`、`ship.yaml` | 两条流程共用的隐藏积木 |
| `playbooks/roles/` | 每个角色一个文件夹：用哪档模型、做事规矩 |
| `playbooks/defaults/main.yaml` | 模型分档，换模型只改这里 |
| `playbooks/sidekick/` | 负责人：陪你聊、记录，你说「开始做」才启动 |
| `playbooks/scripts/` | 提 PR、等 CI、合并：脚本，不用 AI |
| `skills/ui-tester/` | 界面测试员技能，附 `make_report.py`（生成带标注的 HTML 报告） |

## 安装

需要：[Paseo](https://paseo.sh) 0.16 以上并装了 Playbooks 插件；`claude`、`codex`、`devin` 都已登录；`gh` 已登录；Python 3。

```bash
git clone https://github.com/srmming/ming-agent-orchestration
cd ming-agent-orchestration
./install.sh project /你的/项目/路径   # 复制到项目的 .paseo/plugins/playbooks/profiles/ming/
./install.sh skill                    # 给 Claude Code 和 Codex 装界面测试员技能
```

然后在项目里把 `.paseo/plugins/playbooks/profiles/ming/` 提交并推送（隔离运行从 origin 读流程），再在 Paseo 的 Playbooks 页面 › Profiles 打开 **ming**。

Codex 要「快速」：在 `~/.codex/config.toml` 写 `service_tier = "priority"`。Paseo Playbooks 没法按步骤单独设。

## 怎么用

- 在 Playbooks 页面右边的 Sidekick 栏**跟负责人聊**。随便构思，它只记任务，不动手。
- 说**「开始做」**就开工。它自己选 `feature`（复杂的会用两个模型同时规划）或 `quickfix`。
- 说**「快修：改什么」**走短流程。
- 它定不了的事，会在 Playbooks 面板或聊天里停下来问你。
- **单独叫界面测试员**：在任何 Claude Code 或 Codex 对话里说「像用户一样把这个 app 每个界面点一遍」。报告放在 `~/ui-test-reports/`。

## 已知限制

- 并行是按任务并行：每个任务单独一次运行、单独一个 worktree，最后由合并步骤把分支合到一起。界面任务要等后端分支合完才开始。
- 要真点 Mac 上的 app，得有人开一次「屏幕录制」和「辅助功能」权限。没开时，界面测试员会写明哪些没测到。
- 合并是 CI 通过后由脚本执行 `gh pr merge`，不依赖 GitHub 的自动合并设置。如果仓库规则要求人工批准，合并这一步会失败并告诉你。

## 许可

[MIT](LICENSE)
