"""Knowledge-base snapshot: the card store in one file, so the system never depends on
a website being up (Guide Section 5). Published as a GitHub release asset, not committed.

    python -m src.snapshot export --cards-dir data/cards --out kb-snapshot.tar.gz
    python -m src.snapshot import --file kb-snapshot.tar.gz --cards-dir data/cards [--force]

The archive holds cards.jsonl, card_sources.jsonl and manifest.json (counts per source
and a SHA-256 per file). Import reads only those three names, checks every checksum and
validates every row against the contracts before it replaces anything. Then run
ingestion (python -m src.cli with KB_DATABASE_URL) to chunk, embed and index them.
"""

import argparse
import hashlib
import io
import json
import shutil
import sys
import tarfile
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gonogo_ingest.store import CARDS_FILE, SOURCES_FILE, load_store

MANIFEST = "manifest.json"
FORMAT = 1
MEMBERS = (CARDS_FILE, SOURCES_FILE)


class SnapshotError(ValueError):
    """A snapshot that must not be loaded."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def export_snapshot(cards_dir: Path, out: Path) -> dict[str, Any]:
    """Write cards_dir's store to `out` (.tar.gz). Returns the manifest."""
    records = load_store(cards_dir)  # validates every row before we publish it
    if not records:
        raise SnapshotError(f"no card store in {cards_dir}")
    files = {name: (cards_dir / name).read_bytes() for name in MEMBERS}
    manifest = {
        "format": FORMAT,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "cards": len(records),
        "sources": sum(len(r.sources) for r in records.values()),
        "cards_by_source": dict(sorted(Counter(r.card.source for r in records.values()).items())),
        "sha256": {name: _sha256(data) for name, data in files.items()},
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(out, "w:gz") as tar:
        for name, data in [*files.items(), (MANIFEST, json.dumps(manifest, indent=2).encode())]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = 0  # same content, same archive bytes
            tar.addfile(info, io.BytesIO(data))
    return manifest


def _read_members(snapshot: Path) -> dict[str, bytes]:
    """The three expected files, by exact name; anything else is refused."""
    expected = {*MEMBERS, MANIFEST}
    found: dict[str, bytes] = {}
    with tarfile.open(snapshot, "r:gz") as tar:
        for member in tar.getmembers():
            if member.name not in expected or not member.isfile():
                raise SnapshotError(f"unexpected entry in snapshot: {member.name!r}")
            handle = tar.extractfile(member)
            if handle is None:
                raise SnapshotError(f"cannot read {member.name}")
            found[member.name] = handle.read()
    missing = expected - set(found)
    if missing:
        raise SnapshotError(f"snapshot is missing {sorted(missing)}")
    return found


def import_snapshot(snapshot: Path, cards_dir: Path, force: bool = False) -> dict[str, Any]:
    """Restore a snapshot into cards_dir. Returns its manifest."""
    if load_store(cards_dir) and not force:
        raise SnapshotError(f"{cards_dir} already has a card store; use --force to replace it")
    files = _read_members(snapshot)
    manifest: dict[str, Any] = json.loads(files[MANIFEST])
    if manifest.get("format") != FORMAT:
        raise SnapshotError(f"unknown snapshot format {manifest.get('format')}")
    for name in MEMBERS:
        if _sha256(files[name]) != manifest["sha256"].get(name):
            raise SnapshotError(f"checksum mismatch for {name}: the file is damaged or changed")

    with tempfile.TemporaryDirectory() as tmp:
        staged = Path(tmp)
        for name in MEMBERS:
            (staged / name).write_bytes(files[name])
        records = load_store(staged)  # every row validated against the contracts
        if len(records) != manifest["cards"]:
            raise SnapshotError("card count does not match the manifest")
        cards_dir.mkdir(parents=True, exist_ok=True)
        for name in MEMBERS:
            shutil.copyfile(staged / name, cards_dir / f"{name}.tmp")
        for name in MEMBERS:
            (cards_dir / f"{name}.tmp").replace(cards_dir / name)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="snapshot", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    exp = sub.add_parser("export")
    exp.add_argument("--cards-dir", type=Path, default=Path("data/cards"))
    exp.add_argument("--out", type=Path, required=True)
    imp = sub.add_parser("import")
    imp.add_argument("--file", type=Path, required=True)
    imp.add_argument("--cards-dir", type=Path, default=Path("data/cards"))
    imp.add_argument("--force", action="store_true", help="replace an existing card store")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if args.command == "export":
            manifest = export_snapshot(args.cards_dir, args.out)
        else:
            manifest = import_snapshot(args.file, args.cards_dir, args.force)
    except SnapshotError as exc:
        print(f"snapshot: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(manifest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
