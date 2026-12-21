# Scheduled collection and pipeline (launchd)

Date: 2026-12-20. Status: approved and built (2026-12-20); all three agents running since 2026-12-21 02:55 UTC. It replaces the bash loop in the main spec's "Polling and
credit spending", and reverses "the pipeline is run by hand, never automatically" (CLAUDE.md, and the dedupe spec's
non-goal "running the pipeline from the collector loop or on a schedule").

## Why

- The bash loop stopped quietly. The last raw file is from 2026-12-18 13:10 UTC, and nothing ran until 2026-12-20,
  so about two days of news was lost. The main spec named this risk and launchd as the fix "for long-running or
  unattended collection".
- The user wants the summaries and the database to keep up with collection without running the pipeline by hand
  (user, 2026-12-20).

## Goals, non-goals

- Goal: collection runs every quarter hour and survives reboots, logouts and closed terminals.
- Goal: the database and summaries are at most about an hour behind collection.
- Non-goal: changing what is collected, the credit budget, the judge or the summaries. `fetch.py` and
  `tracker.pipeline` are unchanged.
- Non-goal: waking a sleeping Mac. launchd can't, and missed fetches are lost. See "Sleep".

## Design

Three LaunchAgents (user, 2026-12-20: "move data collection to a launch agent too"), kept in the repo under
`scheduling/` and installed by `scheduling/install.sh`:

| Agent | Runs | When | Log |
|---|---|---|---|
| `local.newstracker.fetch` | `scheduling/run_fetch.sh` → `fetch.py` | :00, :15, :30, :45 | `logs/fetch.log` |
| `local.newstracker.pipeline` | `scheduling/run_pipeline.sh` → `python -m tracker.pipeline --limit 500` | hourly at :05 | `logs/pipeline_runs.log` |
| `local.newstracker.awake` | `/usr/bin/caffeinate -is` | always (restarted if it exits) | none |

- **Collection.** One `fetch.py` run is already one tick (2 calls) that keeps its place in `data/rotation_state.json`
  and checks the rolling 192-credit budget itself, so nothing in it changes. `StartCalendarInterval` puts ticks on
  the quarter hours, so the loop's drift goes away.
- **Pipeline.** Hourly, five minutes after a fetch. How often it runs doesn't change the cost: each article is judged
  once and each call summarized once. At current rates (about $0.0002 an article judged, $0.0002 a summary, about 2.8
  kept articles a call) a day of collection costs about $0.15. `--limit 500` caps one run at about $0.25 even if a
  prompt-version bump starts re-judging everything; the rest is done on later runs.
- **Conflicts.** launchd never starts a second copy of a job that is still running. If `pipeline_monitor.py` or the
  answer page has the database open, the pipeline says it's in use and exits, and the next hour catches up. While the
  pipeline writes (seconds once caught up), the answer page shows its "busy" message.
- **Logs.** The pipeline's own log (`logs/pipeline.log`, failed judge and summary calls) is unchanged. Each scheduled
  run's printed output (the funnel table and costs) goes to `logs/pipeline_runs.log`, with a UTC timestamp line.
- **Credentials.** `fetch.py` reads `NEWSDATA_API_KEY` from `.env` as before. The pipeline's Claude client uses the
  `ant auth login` profile under the home directory, which launchd jobs can read.
- **Paths.** The plists in the repo are templates with `__ROOT__` in place of the project folder; `install.sh`
  fills it in, writes them to `~/Library/LaunchAgents/` and loads them with `launchctl bootstrap`.

## Sleep

The Mac's sleep setting is 1 minute. launchd doesn't wake a sleeping Mac, and after a wake it runs one catch-up run of
each job, so missed fetches are lost. The `awake` agent keeps a `caffeinate -is` running: `-i` stops idle sleep, `-s`
stops system sleep on mains power. Closing the lid on battery still sleeps the Mac. This changes no system setting,
and `install.sh uninstall` removes it with the others.

## Backup stays manual (user decision, 2026-12-21)

The iCloud Drive backup of `data/raw/` (to `felix_backup`) was tried as a fourth agent, hourly at :10, and is run by
hand instead. Why: macOS privacy protection blocks launchd jobs from iCloud Drive. The first scheduled run failed with
`open: Operation not permitted` on the backup folder. The only fix is to give `/bin/sh` Full Disk Access, and then
every shell script that launchd or cron runs as the user could read the whole disk, which is too much to open up for
one small copy. The raw data is small (9.4 MB, 479 files on 2026-12-21) and the main risk is losing the Mac, so an
occasional hand backup is enough.

`scheduling/run_backup.sh` does it: it copies only new files in `data/raw/` (`rsync --ignore-existing`, so nothing in
the backup is overwritten or deleted), then a checksum dry run reports any file that differs from the backup. Run it
from a terminal that already has iCloud Drive access (the Claude app's terminal does):

```bash
scheduling/run_backup.sh | tee -a logs/backup.log
```

## Operating it

```bash
scheduling/install.sh            # install or reinstall all three agents
scheduling/install.sh status     # loaded?, last exit code, last log lines
scheduling/install.sh uninstall  # stop and remove all three
launchctl kickstart gui/$(id -u)/local.newstracker.pipeline   # run the pipeline now
```

Running the pipeline by hand still works; if the scheduled run is in progress it says the database is in use.

## Build notes (2026-12-20)

- `install.sh` refuses to load the fetch agent while the old bash loop is running, since two collectors would double
  the call rate and race on `data/rotation_state.json`. At install time the user had restarted the loop
  (2026-12-21 02:21 UTC), so the pipeline and awake agents were loaded and the fetch agent waits for the loop to be
  stopped and `install.sh` rerun.
- First scheduled pipeline run (kickstarted, 2026-12-21 02:29 UTC, exit 0): it loaded 473 calls, judged 500 articles
  and wrote 71 summaries for $0.11, no failures. The 500 cap left 265 articles of the 2026-12-16 to 12-18 backlog for
  the next hourly run, as designed.
- The user stopped the bash loop and the fetch agent was loaded at 2026-12-21 02:55 UTC. Its first tick (kickstarted)
  fetched NVDA and BRK.B, continuing the rotation where the loop left off (LIN, WELL), exit 0.
