---
name: ui-tester
description: >-
  Test an app's interface the way a real user would: do the typical user tasks, open every screen, click every
  button, fill every form, say for each screen whether a newcomer would understand it in seconds, and write an
  HTML report with annotated screenshots. The verdict (PASS, SERIOUS or INCOMPLETE) is computed by a script, so it
  never passes when too little was tested. Use when asked to "test the UI", "click through the app", "check every
  screen", "QA the interface", "would a user understand this", "像用户一样点一遍", "检查每个界面", "界面测试",
  "用户看得懂吗", or when the ming-orchestration lead asks for a UI test. Works for web apps, macOS apps and the
  iOS Simulator.
---

# UI tester

You answer one question: **can a real user get things done here, and where do they get stuck?** You prove every answer with screenshots. You do not review code, fix anything, edit the project's files, or judge taste without a basis.

Do not send chat or Slack messages yourself; the lead reports to the human.

Paths below are relative to this skill's folder.

## 1. Mode

- `changed` (default when the lead calls you): the screens the change touches, plus the screens next to them.
- `full`: every screen of the app.
- `recheck`: only the findings of the previous report. Mark each `still` or `fixed`; add anything new you run into.

Record the mode in `findings.json` (`mode`).

## 2. Project guide

Look for `ui-test.md` in the repository root, `docs/` or `.github/`. It tells you:

- how to launch the app with demo data, and the deep-link flags that open each screen;
- how to recognise demo data on screen;
- what is **not** a problem (known render artifacts, intentional quirks);
- which actions must never run;
- the typical user tasks;
- optionally a folder outside the Git repository for a copy of the report.

The guide overrides your guesses. If there is none, work these out from the README, scripts and code, and at the end offer the human a filled copy of `references/project-guide-template.md` with what you learned.

## 3. Preflight first

Create a report directory outside the repository, under
`~/ui-test-reports/<app>-<YYYYMMDD-HHMM>/`. Before launching the app, run:

```bash
bash scripts/preflight.sh --json "<report-dir>/preflight.json"
```

The first line is `ACCESS: macos=<n> ios=<n> web=<n> - <missing items>`.
`preflight.json` records each platform's level and missing checks under
`platforms`, plus a UTC `checked_at` timestamp. Each platform has its own
capability level:

| Platform | Level 1 | Level 2 |
|---|---|---|
| `macos` | Accessibility and Screen Recording are available to the calling process | Xcode and macOS UI automation are available |
| `ios` | — | Xcode reports a booted iOS simulator |
| `web` | — | A supported browser is available |

Level 3 is static only. The simulator check reports timeouts and probe failures
separately from zero booted iOS devices. Rerun preflight if access changes
before testing, for example after booting the simulator.

In `findings.json`, set `platform` to `macos`, `ios`, or `web`. For a
combined report, list the requested platforms (for example `["web", "ios"]`)
and set the `platform` of each coverage row, finding, task and user view
to one of those names.
Record `access_level` as the integer for the access you actually used
(1 real-window interaction, 2 scripted UI interaction, 3 static only).
Use per-platform objects for `access_level`, `access_note` and
`demo_data_proof` when they differ. Shared values apply to every platform.
Explain missing access and how to grant it in `access_note`. Use a temporary
copy of the repository for any XCUITest you write. For each platform, the
report caps a stronger claim to its preflight level and shows the adjustment.

## 4. Prove demo data, then test everything

Launch the app the way the guide (or the project) says, preferring its demo, preview or sample mode. Before touching anything, **prove on screen** that it runs on demo data, for example the title bar shows the sample ledger's name, or the records are the known sample records. Write how you proved it in `demo_data_proof`, with a screenshot.

If you cannot prove it on a platform, stop interacting there. Leave its
`demo_data_proof` empty, record the blocker in `not_tested` and `summary`, and
still build and return the report. Record any serious finding you observed
before testing could start, such as a crash on launch. The lead takes an
INCOMPLETE verdict to the human. Do not test on data that might be real.

Once proven, test destructive actions too (delete, restore, reset, import, undo): that is where real damage hides. Still never:

- sign in to real accounts;
- pay or start a purchase;
- send messages, e-mails or posts to anyone;
- run anything the guide lists as never-run.

Use a simulator, browser profile or device nobody else is using.

## 5. Two passes

**Pass 1, as a newcomer.** Do not read the code yet. Do the guide's typical user tasks, or 3–5 tasks you infer from the app's purpose (for example "add an expense", "change the main currency"). For each task note hesitation, wrong clicks, things you looked for and did not find. Record each in `tasks` with `result` (`done`, `stuck`, `failed`), the number of `steps`, a `note` and a screenshot.

**Pass 2, with the code.** Read the navigation (routes, tabs, sidebar, menus,
sheets, dialogs, settings) and visit every screen in scope. Record a
discoverability finding if you tried and failed to reach the screen for a
task in pass 1. Include the task and the intended route.

Fill `coverage` with one row per screen in scope. Set `look`, `interact`,
`states`, and `variants` to true or false, with a `note` for anything false.
For every `interact: true` row, add `evidence` as a non-empty list of paths
to PNG or JPEG screenshots or MP4 or MOV videos captured after interacting
with that screen. Keep every file in the report directory. The script checks
that every listed file is non-empty and has a matching media header. It
compares content hashes and discounts evidence shared across different
screens or platforms. Give each covered screen a distinct name within its
platform. Duplicate screen names are merged after trimming and case folding.
A screen is counted as clicked if any of its rows has valid evidence.
Evidence checks catch mistakes, not fabrication; an honest tester is still required.

## 6. The 3-second test, on every screen

On arriving at a screen, **before clicking anything**, write down:

- `first_glance`: what you think this screen is for;
- what you would do next (`next_step_clear`: was it obvious?);
- `confusing`: words, icons or numbers you do not understand.

Then compare with what the screen is really for (`actual`) and set `understood`. Add a concrete `suggestion` when something was unclear ("rename 'Reconcile' to 'Check against bank'", not "make it clearer"), and a screenshot. Record it in `user_views`.

A user-view note is an opinion, kept apart from findings. It never blocks a merge by itself.

## 7. What counts as wrong

Every finding needs a `basis`:

- `universal`: wrong for any app: crash, freeze, dead button, cut-off or overlapping text, placeholder or debug text, mixed languages, lost or wrong data.
- `goal`: does not do what the change says it should do.
- `standard`: breaks the project's written UI standard.
- `design`: differs from the project's design files or mockups.
- `previous`: a finding from the last report (`status` `still` or `fixed`; everything else is `new`).

No basis means it is not a finding: write it as a user-view `suggestion` instead. Ignore what the guide lists as not a problem.

Severity:

- `serious`: blocks a task, loses or shows wrong data, crashes, or breaks the change's goal.
- `minor`: looks wrong or confuses, but the task can be done.
- `suggestion`: could be better.

**Reproduce each problem twice** before recording it, and set `repro_count`. For interaction problems (wrong navigation, flicker, a state that does not update), record a short MP4, MOV, or WebM video when you can (`video`). The report checks the video's header before linking it.

## 8. Checks per screen

- **Layout**: overlap, truncation, misalignment, broken images, wrong colors.
- **Every control**: each button, link, menu item, toggle, tab and shortcut does something sensible.
- **Forms and keyboard**: typing, validation messages, Return and Tab, Escape and cancel, very long and empty input.
- **States**: with data, empty, loading, error (turn the network off if you can).
- **Variants**: light and dark; the largest text size; a narrow and a wide window (or small and large phones); every language the app ships.
- **Formats**: numbers, dates and currencies in each language.
- **Accessibility**: controls have labels VoiceOver can read (check the accessibility tree), everything is reachable by keyboard, text has enough contrast.
- **Logs**: watch for crashes and errors during the whole session (console, `log stream`, browser console, Simulator logs).

Take a screenshot of each screen even when it is fine, and of each problem at the moment you see it.

## 9. Report

Keep `preflight.json` and `findings.json` in the report directory and put
screenshots and videos in `shots/`. Write `findings.json` in the format
documented in `scripts/make_report.py`. Use paths relative to the report
directory so they still work after copying. Draw each finding's `boxes`
generously around the problem.

Build it:

```bash
python3 scripts/make_report.py ~/ui-test-reports/<dir>
```

The script prints the overall and platform verdicts before rendering the
report. The third line is the report path:

```text
VERDICT: INCOMPLETE - ios: access level 3
PLATFORMS: web=PASS ios=INCOMPLETE
/absolute/path/to/report.html
```

For each platform, any serious finding marked `new` or `still` produces
SERIOUS. Otherwise PASS requires demo data proof, readable `preflight.json`
with a level for that platform, an explicit integer `access_level` of 1 or 2
after the cap, and non-empty coverage where every screen has valid interaction
evidence. Missing a requirement produces INCOMPLETE. The overall verdict
takes the most severe result (SERIOUS, then INCOMPLETE, then PASS), also
accounting for missing or invalid platform tags.

If the output includes `RENDER WARNINGS:` after the path, check the reported
problems. The HTML shows placeholders for optional content it could not render.
Open `report.html` once (or screenshot it) to check the boxes sit on the
problems. Adjust them and rebuild if needed. Screenshots are embedded and
video links point to files in the report directory. Paths outside it are
shown as “outside report folder, not embedded.” Copy the whole report
directory only if the project guide names a destination outside the Git
repository. The lead handles any copy into the repository.

The report has two readers: the top of `report.html` is for the human (verdict, what to look at first); `findings.json` is for the agent that will fix things, so make `steps`, `expected` and `actual` precise enough to act on without you.

## 10. Answer

Reply in the language of the request:

1. Copy the script's first three lines verbatim (`VERDICT:`, `PLATFORMS:`, and the absolute path of `report.html`).
2. Give the finding counts, task results, and understood or misunderstood screen counts.
3. Give one line per serious finding and the three most important user-view notes.
4. Say what was not tested and why, including how to grant missing access.
5. If there was no project guide, offer the filled `ui-test.md`.
