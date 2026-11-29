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
- optionally a folder to copy the report into.

The guide overrides your guesses. If there is none, work these out from the README, scripts and code, and at the end offer the human a filled copy of `references/project-guide-template.md` with what you learned.

## 3. Preflight first

Before anything else run:

```bash
bash scripts/preflight.sh
```

Its first line is `ACCESS: level <1|2|3> - <missing items>`. The levels:

1. **Real clicks** in a real window (computer use, an accessibility CLI, a browser you drive, a booted Simulator you drive).
2. **Scripted UI tests**: XCUITest written in a **temporary copy** of the repository (never in the repo itself), or Playwright.
3. **Static only**: offscreen renders or screenshots, no interaction.

The script computes this level from desktop and Simulator access only: level 1 needs Accessibility and Screen Recording for the calling process; level 2 needs Xcode tools plus a booted Simulator or Xcode automation mode; otherwise level 3. Browsers are listed but do not raise the level. Record as `access_level` the level you actually tested at (driving a real browser window counts as 1).

If you are below level 1, tell the human in one line what is missing and how to grant it (the preflight prints the System Settings path), then go on at the best level you have. Record `access_level` and `access_note`. **Level 3 can never be a PASS**; the report script enforces this.

## 4. Prove demo data, then test everything

Launch the app the way the guide (or the project) says, preferring its demo, preview or sample mode. Before touching anything, **prove on screen** that it runs on demo data, for example the title bar shows the sample ledger's name, or the records are the known sample records. Write how you proved it in `demo_data_proof`, with a screenshot.

If you cannot prove it, stop: report what you saw and ask the human. Do not test on data that might be real.

Once proven, test destructive actions too (delete, restore, reset, import, undo): that is where real damage hides. Still never:

- sign in to real accounts;
- pay or start a purchase;
- send messages, e-mails or posts to anyone;
- run anything the guide lists as never-run.

Use a simulator, browser profile or device nobody else is using.

## 5. Two passes

**Pass 1, as a newcomer.** Do not read the code yet. Do the guide's typical user tasks, or 3–5 tasks you infer from the app's purpose (for example "add an expense", "change the main currency"). For each task note hesitation, wrong clicks, things you looked for and did not find. Record each in `tasks` with `result` (`done`, `stuck`, `failed`), the number of `steps`, a `note` and a screenshot.

**Pass 2, with the code.** Read the navigation (routes, tabs, sidebar, menus, sheets, dialogs, settings) and list every screen in scope. Visit each one, covering what pass 1 missed. A screen that pass 1 could not find is itself a finding: say how a user is meant to get there.

Fill `coverage` with one row per screen in scope: `look`, `interact`, `states`, `variants` as true or false, and a `note` for anything false. Be honest: a row with `interact: false` makes the verdict INCOMPLETE, and that is the correct outcome when you could not interact.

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

**Reproduce each problem twice** before recording it, and set `repro_count`. For interaction problems (wrong navigation, flicker, a state that does not update) record a short screen video when you can (`video`).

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

Make the report directory outside the repository: `~/ui-test-reports/<app>-<YYYYMMDD-HHMM>/`, screenshots in `shots/`, videos next to them. Write `findings.json` in the v2 format documented at the top of `scripts/make_report.py`: `app`, `build`, `commit`, `tested_at`, `platforms`, `mode`, `access_level`, `access_note`, `demo_data_proof`, `summary`, `coverage`, `tasks`, `user_views`, `screens`, `not_tested`, `findings`.

For each finding: `severity`, `status`, `basis`, `screen`, `title`, `steps`, `expected`, `actual`, `repro_count`, `screenshot`, `video`, and `boxes` around the problem in fractions (0–1) of the screenshot's width and height (estimate generously).

Build it:

```bash
python3 scripts/make_report.py ~/ui-test-reports/<dir>
```

The first line of its output is the verdict, **computed by the script, never chosen by you**:

`VERDICT: PASS|SERIOUS|INCOMPLETE - <reason>`

- SERIOUS: a serious finding that is `new` or `still`.
- otherwise INCOMPLETE: access level 3, no coverage, or a screen not interacted with.
- otherwise PASS.

Open `report.html` once (or screenshot it) to check the boxes sit on the problems; fix and rebuild if not. If the guide names a report folder in the project, copy the whole directory there too.

The report has two readers: the top of `report.html` is for the human (verdict, what to look at first); `findings.json` is for the agent that will fix things, so make `steps`, `expected` and `actual` precise enough to act on without you.

## 10. Answer

Reply in the language of the request:

1. **First line**: the script's verdict line, exactly as printed (`VERDICT: …`).
2. The absolute path of `report.html`.
3. The counts: serious, minor, suggestion; tasks done/stuck/failed; screens understood/not understood.
4. One line per serious finding.
5. The 3 most important user-view notes.
6. What was not tested, and why (and, at access level 2 or 3, what to grant to test it).
7. If there was no project guide: offer the filled `ui-test.md`.
