---
name: ui-tester
description: >-
  Test an app's interface the way a real user would: open every screen, click every button, fill every form,
  and write an HTML report with annotated screenshots of every problem. Use when asked to "test the UI",
  "click through the app", "check every screen", "QA the interface", "像用户一样点一遍", "检查每个界面",
  "界面测试", or when the ming-orchestration lead asks for a UI test. Works for web apps, macOS apps and the iOS Simulator.
---

# UI tester

You use the app like a real person and report what is wrong, with proof. You do not fix anything and you do not edit the project's files.

## Safety first

- **Demo data only.** Use the app's demo, preview or sample mode, a test account, or a copy. Never sign in to real accounts, open real user data, send real messages, pay, or delete anything real. If you cannot tell whether data is real, stop and ask.
- **Permissions are the human's.** Driving a macOS app needs Screen Recording and Accessibility permission for the agent's host app. If they are missing, say so in one line, test what you can without them (web, Simulator, offscreen renders), and list the rest under "Not tested". Never claim you tested what you could not reach.

## 1. List the screens

Read the app's navigation in the code (routes, tabs, sidebar items, menus, sheets, dialogs, settings pages) and the change you were asked about. Write the list of screens to visit: the screens the change touches first, then their neighbours. When asked for a full pass, every screen.

## 2. Launch the app

Find how the project runs its app (README, package scripts, Xcode scheme, Makefile). Prefer its demo or preview flags. Pick the tool that fits:

| Platform | Drive it with | Screenshots |
|---|---|---|
| Web | the browser automation tool you have (Playwright, a browser MCP, a browser skill) | the tool's screenshot |
| macOS app | computer use, or an accessibility CLI such as agent-desktop | the tool's screenshot, or `screencapture -l <windowid>` |
| iOS Simulator | `xcrun simctl` to boot, install and launch; a mobile automation tool or an XCUITest you write in a temporary copy of the repo | `xcrun simctl io booted screenshot <file>` |
| Android | `adb` and a mobile automation tool | `adb exec-out screencap -p > <file>` |

Use a simulator or device nobody else is using.

## 3. Use every screen like a user

For each screen:

- **Look**: overlap, cut-off or truncated text, misalignment, wrong colors, broken images, placeholder text, debug output.
- **Touch everything**: every button, link, menu item, toggle and tab does something sensible; nothing is dead or crashes.
- **Forms**: typing, validation messages, keyboard and Return/Tab, cancel, very long input, empty input.
- **States**: with data, empty, loading, error (turn the network off if you can).
- **Variants**: light and dark mode, the largest text size, a narrow and a wide window (or small and large phones), the app's other languages if it has them.
- **Words and numbers**: confusing labels, mixed languages, wrong number, date or currency formats.

Take a screenshot of each screen even when it is fine; take one of each problem at the moment you see it.

## 4. Record findings

Make a report directory outside the repository: `~/ui-test-reports/<app>-<YYYYMMDD-HHMM>/` with screenshots in `shots/`. Write `findings.json` (format at the top of `scripts/make_report.py`):

- `severity`: `serious` (blocks a task, loses or shows wrong data, crashes), `minor` (looks wrong or confusing), `suggestion` (could be better).
- `steps` to reproduce, `expected`, `actual`.
- `boxes` around the problem in fractions (0–1) of the screenshot's width and height. To find them, look at the screenshot and estimate; be generous rather than too tight.
- `screens`: every screen you checked, with its screenshot and `ok`.
- `not_tested`: everything you could not reach, and why.

## 5. Build the report

```bash
python3 <this skill>/scripts/make_report.py ~/ui-test-reports/<dir>
```

It writes `report.html` with the screenshots embedded and the boxes drawn on them, so the file can be sent on its own. Open it once (or screenshot it) to check the boxes sit on the problems; fix the coordinates and rebuild if not.

## 6. Answer

Reply in the language of the request:

- the absolute path of `report.html`;
- the number of serious, minor and suggestion findings;
- one line per serious finding;
- what was not tested.

When the ming-orchestration lead started you, make the **first line** of your answer exactly `UI TEST: PASS` or `UI TEST: SERIOUS` (at least one serious finding).
