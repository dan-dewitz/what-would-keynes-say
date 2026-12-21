#!/bin/sh
# Run by hand, not by launchd: copy new files in data/raw/ to iCloud Drive (felix_backup).
#   scheduling/run_backup.sh | tee -a logs/backup.log
# Manual on purpose (user, 2026-12-21): macOS blocks launchd jobs from iCloud Drive ("Operation not permitted"),
# and the only fix, Full Disk Access for /bin/sh, would give every launchd or cron shell script access to the whole disk.
# Run it from a terminal that already has iCloud Drive access (the Claude app's terminal does).
# Only data/raw/ (user, 2026-12-15). --ignore-existing: never overwrite or delete anything in the backup.
# Then a checksum dry run: any file that differs from the backup is reported and the run exits 1.
cd "$(dirname "$0")/.." || exit 1
DEST="$HOME/Library/Mobile Documents/com~apple~CloudDocs/felix_backup/data/raw/"
stamp=$(date -u +%Y-%m-%dT%H:%M:%SZ)
fail() { echo "$stamp backup FAILED: $1"; exit 1; }

mkdir -p "$DEST" || fail "can't create $DEST"
copied=$(rsync -a --ignore-existing --itemize-changes data/raw/ "$DEST" 2>&1) || fail "copy: $copied"
check=$(rsync -anc --itemize-changes data/raw/ "$DEST" 2>&1) || fail "check: $check"

new=$(printf '%s\n' "$copied" | grep -c '^>f')
differ=$(printf '%s\n' "$check" | grep '^[<>c.]f')
total=$(find data/raw -name '*.json' | wc -l | tr -d ' ')
if [ -n "$differ" ]; then
  echo "$stamp backup WARNING: $new new files copied, but these differ from the backup (left as they are):"
  echo "$differ"
  exit 1
fi
echo "$stamp backup ok: $new new files copied, all $total raw files match the backup"
