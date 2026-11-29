# Models: exact `create_agent` settings per role

Copy these into Paseo's `create_agent`. Change a model here and everywhere follows.
If a call is refused, check the ids with `list_models` / `inspect_provider` instead of guessing.

| Role | `provider` | `settings` | Edits code |
|---|---|---|---|
| Planner A | `claude/claude-opus-5-5` | `{ "modeId": "plan", "thinkingOptionId": "medium" }` | no |
| Planner B | `devin/gemini-4-neon-high` | `{ "modeId": "plan", "thinkingOptionId": "medium" }` | no |
| Backend developer, fixer, CI fixer | `codex/gpt-6.2-sol` | `{ "modeId": "full-access", "thinkingOptionId": "high", "features": { "service_tier": "priority" } }` | yes |
| UI developer | `claude/claude-opus-5-5` | `{ "modeId": "bypassPermissions", "thinkingOptionId": "medium" }` | yes |
| Integrator | `claude/claude-opus-5-5` | `{ "modeId": "bypassPermissions", "thinkingOptionId": "medium" }` | yes (merges) |
| Slimmer | `claude/claude-opus-5-5` | `{ "modeId": "bypassPermissions", "thinkingOptionId": "medium" }` | yes (deletes only) |
| Reviewer | `codex/gpt-6.2-sol` | `{ "modeId": "full-access", "thinkingOptionId": "high", "features": { "service_tier": "priority" } }` | no |
| UI tester | `codex/gpt-6.1-terra` | `{ "modeId": "full-access", "thinkingOptionId": "high", "features": { "service_tier": "priority" } }` | no |

- `service_tier: "priority"` is Codex's **Fast** speed.
- Put the role brief from `roles/<role>.md` in `settings.systemPrompt`, and the task in `initialPrompt`.
- Read-only roles (planners, reviewer, UI tester) are read-only by instruction. After they finish, run `git -C <dir> status --porcelain` in their workspace: any change means the role broke its rule; discard it with the human's OK and tell them.
