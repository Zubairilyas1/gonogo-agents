"""Prompt and rubric registry: a versioned file must never change once registered.

Every verdict records the rubric and prompt versions it used (demand_pain@v1 ...), and
the verdict cache key contains them. If someone edited demand_pain@v1.yaml in place,
old verdicts and cached results would silently mean something else. So:

  config/registry.lock.json   {"files": {"rubrics/demand_pain@v1.yaml": "<sha256>", ...}}

  check    every versioned file (rubrics/, prompts/) must be in the lock with the same
           hash, and no registered file may disappear       (a CI test runs this)
  update   adds NEW versions only; it refuses to change the hash of an existing version,
           so the only way forward is a new file with the next version

Hashes ignore line endings (Windows checkouts may turn LF into CRLF), so the same text
gives the same hash on every machine.

    python -m src.registry check | update | list
"""

import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

FOLDERS = ("rubrics", "prompts")
LOCK = Path("config") / "registry.lock.json"
VERSIONED = re.compile(r"^(?P<name>[a-z0-9_]+)@v(?P<version>\d+)\.[a-z]+$")


class RegistryError(ValueError):
    """A registered version was changed or removed."""


@dataclass(frozen=True)
class Entry:
    path: str  # relative to the repository root, with "/"
    name: str
    version: int
    sha256: str

    @property
    def tag(self) -> str:
        return f"{self.name}@v{self.version}"


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def scan(root: Path) -> dict[str, str]:
    """Every versioned file under rubrics/ and prompts/: relative path -> hash."""
    found: dict[str, str] = {}
    for folder in FOLDERS:
        for path in sorted((root / folder).glob("*")):
            if path.is_file() and VERSIONED.match(path.name):
                found[path.relative_to(root).as_posix()] = file_hash(path)
    return found


def read_lock(root: Path) -> dict[str, str]:
    path = root / LOCK
    if not path.exists():
        return {}
    files: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))["files"]
    return files


def check(root: Path) -> list[str]:
    """Problems, empty when the registry and the files agree."""
    lock, files = read_lock(root), scan(root)
    problems = [
        f"{path}: changed without a new version (make {_next(path)} instead)"
        for path, digest in files.items()
        if path in lock and lock[path] != digest
    ]
    problems += [
        f"{p}: not registered (run python -m src.registry update)" for p in files if p not in lock
    ]
    problems += [
        f"{p}: registered but removed (old verdicts refer to it)" for p in lock if p not in files
    ]
    return problems


def update(root: Path) -> list[str]:
    """Register new versions. Returns the added paths; refuses any changed or removed one."""
    lock, files = read_lock(root), scan(root)
    broken = [p for p in check(root) if "not registered" not in p]
    if broken:
        raise RegistryError("; ".join(broken))
    added = sorted(p for p in files if p not in lock)
    path = root / LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    merged = dict(sorted({**lock, **{p: files[p] for p in added}}.items()))
    content = json.dumps({"files": merged}, indent=2) + "\n"
    path.write_text(content, encoding="utf-8", newline="\n")  # LF on every system
    return added


def entries(root: Path) -> list[Entry]:
    result = []
    for path, digest in read_lock(root).items():
        match = VERSIONED.match(Path(path).name)
        if match:
            result.append(Entry(path, match["name"], int(match["version"]), digest))
    return sorted(result, key=lambda e: (e.path.split("/")[0], e.name, e.version))


def latest_versions(root: Path, folder: str = "rubrics") -> dict[str, str]:
    """name -> newest registered tag, e.g. {"demand_pain": "demand_pain@v1"}."""
    newest: dict[str, Entry] = {}
    for entry in entries(root):
        if entry.path.startswith(f"{folder}/"):
            if entry.name not in newest or entry.version > newest[entry.name].version:
                newest[entry.name] = entry
    return {name: entry.tag for name, entry in sorted(newest.items())}


def _next(path: str) -> str:
    match = VERSIONED.match(Path(path).name)
    if match is None:
        return path
    suffix = Path(path).suffix
    return f"{match['name']}@v{int(match['version']) + 1}{suffix}"


def repo_root() -> Path:
    """The nearest folder above this file with config/registry.lock.json (the repo, or
    /app in the image, which ships only the lock)."""
    for parent in Path(__file__).resolve().parents:
        if (parent / LOCK).is_file():
            return parent
    return Path.cwd()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    command = args[0] if args else "check"
    root = repo_root()
    if command == "check":
        problems = check(root)
        print("\n".join(problems) or "registry ok")
        return 1 if problems else 0
    if command == "update":
        try:
            added = update(root)
        except RegistryError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        print("\n".join(f"added {p}" for p in added) or "nothing new")
        return 0
    if command == "list":
        for e in entries(root):
            print(f"{e.tag:30} {e.sha256[:12]}  {e.path}")
        return 0
    print("usage: python -m src.registry check | update | list", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
