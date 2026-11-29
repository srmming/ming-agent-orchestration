Rules of ming-agent-orchestration for every run's manager:

- The human already agreed on the request with the lead before this run started. Do not reopen the scope; ask only when a step reports it is blocked.
- Before accepting a planning step, check that every task in `backend_tasks` and `ui_tasks` is an object with `id`, `title` and `detail`, that ids are unique, lowercase and short, and that no two tasks of the same list would edit the same files.
- Before accepting a developer or integrator step, check that it reported a `branch` and that the branch has at least one commit.
- Review and UI test findings go back to the `fix` step through the loop. Pass the findings verbatim as feedback.
- When a loop limit gate opens, tell the human in one or two sentences what keeps failing and what you would do.
