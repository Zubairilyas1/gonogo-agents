#!/usr/bin/env bash
# Export or restore the knowledge-base card store (S11). See jobs/ingestion/src/snapshot.py.
#
#   scripts/kb_snapshot.sh export data/cards kb-snapshot-2026-12-02.tar.gz
#   scripts/kb_snapshot.sh import kb-snapshot-2026-12-02.tar.gz data/cards [--force]
#
# Publish an export as a GitHub release asset (never commit it):
#   gh release upload <tag> kb-snapshot-2026-12-02.tar.gz
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
abs() { python -c 'import os,sys; print(os.path.abspath(sys.argv[1]))' "$1"; }

case "${1:-}" in
  export)
    cards="$(abs "$2")"; out="$(abs "$3")"
    cd "$ROOT/jobs/ingestion" && python -m src.snapshot export --cards-dir "$cards" --out "$out" ;;
  import)
    file="$(abs "$2")"; cards="$(abs "$3")"; shift 3
    cd "$ROOT/jobs/ingestion" && python -m src.snapshot import --file "$file" --cards-dir "$cards" "$@" ;;
  *)
    echo "usage: $0 export <cards-dir> <out.tar.gz> | import <file.tar.gz> <cards-dir> [--force]" >&2
    exit 2 ;;
esac
