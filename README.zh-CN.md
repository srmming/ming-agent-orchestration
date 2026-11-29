# ming-agent-orchestration

[English](README.md) | 简体中文

两个 agent 技能，把 [Paseo](https://paseo.sh) 里的一个对话变成多模型开发团队：负责人陪你聊天构思，你没说「开始做」就只记录不动手；复杂任务由两个模型同时规划；Codex 写代码；做完先减负；Codex 在单独窗口审核；界面测试员像真用户一样操作界面；最后提 PR、等 CI 检查、合并。

> **状态：第一版。** 脚本都测过；整套流程还没在真实项目上完整跑过一次。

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
  slim -- "界面有改动" --> uitest["界面测试员：按用户任务点每个界面，3 秒看懂测试<br/>GPT-6.1 Terra · 高 · 快速<br/>通过 / 严重 / 没测全 → HTML 报告"]:::codex
  review -- "不过（最多 2 轮）" --> fixf["按问题修改<br/>Codex GPT-6.2 Sol"]:::codex
  uitest -- "严重问题（最多 2 轮）" --> fixf
  fixf --> review
  fixf --> uitest
  review -- 通过 --> ready["审核通过，界面测试通过、获准或无需测试"]:::claude
  uitest -- 通过 --> ready
  uitest -- "没测全或没有有效结论" --> uiDecision["问你要重测还是同意上线"]:::you
  uiDecision -- "重测" --> uitest
  uiDecision -- "同意上线" --> ready
  ready --> pr["提 PR"]:::script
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

快修会跑代码审核和 CI，不派界面测试员。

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
| 负责人 | 你正在用的对话（技能） | 不能 | 一直在；只聊天、记录、调度，你说「开始做」才动手 |
| 规划 A | `claude/claude-opus-5-5` · 中 | 不能 | 复杂任务 |
| 规划 B | `devin/gemini-4-neon-high` · 中 | 不能 | 复杂任务，和 A 同时、互相不看 |
| 后端开发 | `codex/gpt-6.2-sol` · 高 · 快速 | 能 | 每个后端任务；修 CI |
| 界面开发 | `claude/claude-opus-5-5` · 中 | 能 | 每个界面任务 |
| 减负 | `claude/claude-opus-5-5` · 中 | 能（只删不加） | 全部开发做完后 |
| 审核 | `codex/gpt-6.2-sol` · 高 · 快速 | 不能 | 减负之后，单独窗口 |
| 界面测试员 | `codex/gpt-6.1-terra` · 高 · 快速 | 不能 | 改了界面才跑，和审核同时 |
| 提 PR / 等检查 / 合并 | 脚本 | — | 不用 AI。合并脚本会再查一次 CI，不全绿就拒绝 |

「快速」就是 Codex 的 `service_tier: priority`。

## 里面有什么

| 路径 | 是什么 |
|---|---|
| `skills/ming-orchestration/SKILL.md` | 负责人：先聊后做、两条流程、怎么派 Paseo agent |
| `skills/ming-orchestration/references/models.md` | 每个角色 `create_agent` 的准确参数，换模型只改这里 |
| `skills/ming-orchestration/references/roles/` | 每个 agent 拿到的角色说明 |
| `skills/ming-orchestration/scripts/` | `open-pr.sh`、`wait-ci.sh`、`merge-pr.sh`：第一行就是结论 |
| `skills/quick-fix/` | 快修单独一个技能：Codex 改、Codex 审、提 PR、等 CI、合并 |
| `skills/ui-tester/` | 界面测试员技能：先查权限，以新用户身份做常见任务，每个界面写「3 秒看不看得懂」；附 `make_report.py`（生成带标注、可单独发送的 HTML 报告，并给出结论 PASS / SERIOUS / INCOMPLETE） |
| `docs/flowchart.html` | 流程图，中英切换 |

## 安装

需要：[Paseo](https://paseo.sh)，`claude`、`codex`、`devin` 都已登录；`gh` 已登录；Python 3.9+。

```bash
git clone https://github.com/srmming/ming-agent-orchestration
cd ming-agent-orchestration
./install.sh   # 把三个技能装进 ~/.claude/skills 和 ~/.codex/skills
```

技能装在你的用户目录下，这台电脑上所有项目都能直接用，不用往项目里复制任何东西。换一台电脑就在那台上 clone 再跑一次 `./install.sh`。要更新：`git pull` 后再跑一次 `./install.sh`。

## 怎么用

在 Paseo 里开一个对话（这样它才有 Paseo 的工具），打开你的项目：

- 说**「负责人模式」**（或「用 ming 编排」）。随便构思，负责人只记任务，不动手。
- 说**「开始做」**就开工。它自己判断走简单还是复杂流程，并告诉你。
- 说**「快修：改什么」**或输入 `/quick-fix` 走短流程，不进负责人模式也能用。
- 必跑的界面测试没测全、修了两轮还不过、合并被拒，或有其他需要你决定的事时，负责人会停下来问你。
- **单独叫界面测试员**：在任何 Claude Code 或 Codex 对话里说「像用户一样把这个 app 每个界面点一遍」。报告放在 `~/ui-test-reports/`。

## 已知限制

- 步骤顺序靠负责人照技能执行，没有插件强制。硬检查交给脚本：没有提交不开 PR，CI 不全绿不合并。
- 并行是按任务并行：每个任务一个 worktree 和分支，最后由合并 agent 合到一起。界面任务要等后端分支合完才开始。
- 在 Mac 上操作真实窗口需要打开「屏幕录制」和「辅助功能」权限。Xcode 界面自动化可提供脚本交互。界面交互没测全，或测试结论缺失、无法读取时，负责人会请你选择重测，或明确同意上线。
- 仓库规则要求人工批准时，合并会被拒，负责人会告诉你。

## 许可

[MIT](LICENSE)
