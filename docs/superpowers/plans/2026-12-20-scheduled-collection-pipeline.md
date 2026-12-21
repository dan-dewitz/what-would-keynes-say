# Scheduled Collection and Pipeline Implementation Plan

**Goal:** Run `fetch.py` every quarter hour and `tracker.pipeline` hourly from launchd, with a `caffeinate` agent
keeping the Mac awake, instead of a bash loop and hand runs.

**Architecture:** No Python changes. `scheduling/` holds two shell wrappers, three plist templates (`__ROOT__` for the
project folder) and `install.sh` (install, status, uninstall).

**Spec:** `docs/superpowers/specs/2026-12-20-scheduled-collection-pipeline-design.md`

## Global Constraints

- Never touch `data/raw/` or `data/probes/`. `fetch.py` and the pipeline are unchanged.
- No bash loop may run alongside the fetch agent (it would double the call rate; the credit guard still caps it at 192).

## Tasks

- [x] 1. `scheduling/run_fetch.sh` and `run_pipeline.sh`: `cd` to the project, run with `.venv/bin/python`, print a
  UTC timestamp line.
- [x] 2. Plist templates: fetch on `StartCalendarInterval` minutes 0/15/30/45, pipeline at minute 5, awake with
  `KeepAlive`. Logs append to `logs/fetch.log` and `logs/pipeline_runs.log`.
- [x] 3. `scheduling/install.sh`: render templates into `~/Library/LaunchAgents/`, `plutil -lint`, `launchctl bootout`
  any old copy, then `bootstrap`; `status` and `uninstall` subcommands.
- [x] 4. Install, `kickstart` fetch and pipeline once, and check both logs: a new raw file, a pipeline run that
  catches up the 2026-12-16 to 12-18 backlog. Pipeline and awake done (2026-12-21 02:29 UTC); fetch
  done once the old bash loop was stopped (2026-12-21 02:55 UTC).
- [x] 5. Docs: main spec (polling section), README (collection and pipeline steps, "How it was built"), CLAUDE.md
  (running the pipeline, design-doc list).
