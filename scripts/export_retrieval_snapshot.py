"""Export S14's embedded kb-db without PowerShell corrupting binary stdout.

Run from the repository root (Docker Desktop must be running):
    python scripts/export_retrieval_snapshot.py --out ../handoff-data/kb-retrieval-2026-12-02.dump

This only writes local files; upload the dump and its checksum after permission.
"""

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

EXPECTED_COUNTS = "1865|2019|0"  # cards, chunks, chunks missing embeddings (DDR-002)
COUNTS_SQL = (
    "SELECT (SELECT count(*) FROM cards), count(*),"
    " count(*) FILTER (WHERE embedding IS NULL) FROM chunks"
)


def export(container: str, output: Path) -> None:
    output = output.resolve()
    repo = Path(__file__).resolve().parents[1]
    if output.is_relative_to(repo):
        raise ValueError("write the database outside the repository (for example ../handoff-data)")
    checksum = output.with_suffix(output.suffix + ".sha256")
    if output.exists() or checksum.exists():
        raise ValueError("output or checksum already exists; choose a new path")
    if not output.parent.is_dir():
        raise ValueError("output directory does not exist")
    counts = subprocess.run(
        [
            "docker",
            "exec",
            container,
            "psql",
            "-X",
            "-U",
            "kb",
            "-d",
            "kb",
            "-v",
            "ON_ERROR_STOP=1",
            "-At",
            "-c",
            COUNTS_SQL,
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if counts != EXPECTED_COUNTS:
        raise ValueError(f"expected {EXPECTED_COUNTS} (cards|chunks|missing vectors), got {counts}")
    # Pass stdout directly to a binary file; Windows PowerShell > can change bytes.
    with output.open("xb") as stream:
        try:
            subprocess.run(
                [
                    "docker",
                    "exec",
                    container,
                    "pg_dump",
                    "-U",
                    "kb",
                    "-d",
                    "kb",
                    "--format=custom",
                    "--no-owner",
                    "--no-privileges",
                ],
                check=True,
                stdout=stream,
            )
        except (OSError, subprocess.CalledProcessError):
            stream.close()
            output.unlink()
            raise
    with output.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    with checksum.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(f"{digest}  {output.name}\n")
    print(f"Exported {output.stat().st_size:,} bytes to {output}")
    print(f"SHA256 {digest}")
    print(f"Checksum: {checksum}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default="s14-kb")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        export(args.container, args.out)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Export failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
