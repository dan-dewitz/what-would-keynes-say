#!/bin/sh
# Run by launchd (local.newstracker.pipeline) hourly at :05: load data/raw/ into DuckDB, judge new articles,
# summarize new calls. --limit caps one run's Claude calls (about $0.25); the rest is done on later runs.
cd "$(dirname "$0")/.." || exit 1
echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) scheduled pipeline run"
exec .venv/bin/python -m tracker.pipeline --limit 500
