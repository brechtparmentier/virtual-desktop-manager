# Time tracking

*[Nederlands](nl/tijdregistratie.md)*

Your desktops are your list of projects, so recording where you are records where
your time goes. While the app runs (also from the system tray), it writes one line
every minute:

```text
%APPDATA%\VirtualDesktopManager\activity\2026-09-06.jsonl
```

One file per day, only added to, never cleaned up. These are hours you worked, so
the size limit that discards `app.log` deliberately does not apply here.

Recording costs next to nothing: the active desktop is in the registry and the time
of the last key press is a counter in user32. No PowerShell, no COM.

## Reports

```text
python activity_report.py                      today
python activity_report.py --days 7             the last week
python activity_report.py --since 2026-09-01 --until 2026-09-05
python activity_report.py --json               machine-readable
python activity_report.py --apps               time per app and window
```

```text
Hours per project (idle threshold 5 min):
  Bookkeeping              3h 48m
  Administration and mail  2h 30m
  total                    6h 18m

Not recorded:
  15:44 - 20:00    4h 16m  sleep
```

## Adjusting the idle threshold

The threshold above which idle time no longer counts as work is part of the
*report*, not of the recording. Every line stores how long the computer had been
idle at that moment, so you can apply any threshold to the same day afterwards. You
do not need to record another week to adjust it:

```text
python activity_report.py --sweep
```

```text
                             2m     5m    10m    15m
  Bookkeeping             3h 45m  3h 48m  3h 53m  3h 58m
  Administration and mail 2h 30m  2h 30m  2h 30m  2h 30m
  total                   6h 15m  6h 18m  6h 23m  6h 28m
```

Which column matches how your day really went? Then pass that value with
`--idle 600`. Only projects with real pauses change; blocks without interruptions
are the same in every column.

## What is deliberately not counted

- **Sleep.** Besides the wall clock, every line stores a counter that stops during
  sleep. If the clock moves on while the counter stands still, the computer was
  asleep and the gap does not count. Looking only at desktop switches would book a
  closed laptop as twelve hours of work.
- **A tracker that was not running.** Every process has its own run number, so a
  restart can be told apart from sleep. Neither counts, but only a restart is
  something to look into, so the report names the difference.
- **The lock screen.** It receives no input, so the idle time rises by itself. No
  separate session messages are needed.

The data is keyed on a desktop's GUID, not on its name or number. Renaming a desktop
does not rewrite your history, and removing one does not shift the others.
