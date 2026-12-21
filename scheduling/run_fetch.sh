#!/bin/sh
# Run by launchd (local.newstracker.fetch) on the quarter hours: one collection tick, 2 API calls.
# fetch.py prints its own timestamp and reads NEWSDATA_API_KEY from .env.
cd "$(dirname "$0")/.." || exit 1
exec .venv/bin/python fetch.py
