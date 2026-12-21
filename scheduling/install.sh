#!/bin/sh
# Install, check or remove the launchd agents that run collection, the pipeline and caffeinate.
#   scheduling/install.sh             install or reinstall all three
#   scheduling/install.sh status      loaded?, last exit code, last log lines
#   scheduling/install.sh uninstall   stop and remove all three
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
AGENTS="local.newstracker.fetch local.newstracker.pipeline local.newstracker.awake"
DEST="$HOME/Library/LaunchAgents"
DOMAIN="gui/$(id -u)"

unload() { launchctl bootout "$DOMAIN/$1" 2>/dev/null || true; }

case "${1:-install}" in
  install)
    mkdir -p "$DEST" "$ROOT/logs"
    for a in $AGENTS; do
      # Two collectors would double the call rate and race on data/rotation_state.json.
      if [ "$a" = local.newstracker.fetch ] && pgrep -f 'while true; do .*fetch\.py' >/dev/null; then
        echo "skipped $a: the old bash fetch loop is still running. Stop it (Ctrl-C in its terminal), then rerun."
        continue
      fi
      sed "s|__ROOT__|$ROOT|g" "$ROOT/scheduling/$a.plist" > "$DEST/$a.plist"
      plutil -lint -s "$DEST/$a.plist"
      unload "$a"
      launchctl bootstrap "$DOMAIN" "$DEST/$a.plist"
      echo "loaded $a"
    done
    ;;
  status)
    for a in $AGENTS; do
      if launchctl print "$DOMAIN/$a" >/dev/null 2>&1; then
        launchctl print "$DOMAIN/$a" | grep -E "^	(state|last exit code|runs) =" | sed "s/^	/$a: /"
      else
        echo "$a: not loaded"
      fi
    done
    echo "--- logs/fetch.log";          tail -n 3 "$ROOT/logs/fetch.log" 2>/dev/null || true
    echo "--- logs/pipeline_runs.log";  tail -n 3 "$ROOT/logs/pipeline_runs.log" 2>/dev/null || true
    echo "--- logs/backup.log";         tail -n 3 "$ROOT/logs/backup.log" 2>/dev/null || true
    ;;
  uninstall)
    for a in $AGENTS; do unload "$a"; rm -f "$DEST/$a.plist"; echo "removed $a"; done
    ;;
  *) echo "usage: $0 [install|status|uninstall]" >&2; exit 2 ;;
esac
