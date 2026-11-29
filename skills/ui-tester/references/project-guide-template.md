# UI test guide

<!-- Save this as ui-test.md in the repository root, docs/ or .github/.
     The ui-tester skill reads it before every run. Keep each section short; delete what does not apply. -->

## Launch with demo data

<!-- The exact command, scheme or URL, and the flag or setting that loads demo data. -->

```bash
# e.g. open build/MyApp.app --args --demo
# e.g. npm run dev  →  http://localhost:5173/?demo=1
```

## Reach each screen

<!-- Deep-link flags, URLs or menu paths, one line per screen. -->

| Screen | How to open it |
|---|---|
| Home | launch |
| Settings | `--screen settings` / ⌘, |

## Recognise demo data on screen

<!-- What the tester must see before touching anything, e.g. "title bar says 试用账本",
     "the first record is 'Sample Coffee −3,20 €'". -->

## Not a problem

<!-- Known render artifacts and intentional behaviour the tester must not report. -->

-

## Never run

<!-- Actions that must not run even on demo data (real network calls, sending, payments, sign-in, ...). -->

-

## Typical user tasks

<!-- 3–5 things a real user comes here to do, written as a user would say them. -->

1.
2.
3.

## UI standard and design files

<!-- Optional: paths to the project's UI standard, design files or mockups. -->

## Report folder

<!-- Optional: an external folder where the tester can copy each report, e.g.
     ~/shared-ui-reports/. The lead handles copies into the Git repository. -->
