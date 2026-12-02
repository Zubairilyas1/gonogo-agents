"""Fail if a service imports a third-party package its image does not install.

A missing pin passes every local test (the dev venv has everything) and only breaks
when the container starts: the orchestrator crash-looped on Kubernetes because httpx
was used but not in its requirements. This check parses each service's imports with
`ast` and compares them with its pinned requirements.txt.

    python scripts/check_requirements.py            # every service
    python scripts/check_requirements.py gateway    # one service
"""

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ROOT / "services"

# Installed into the images from libs/ (see the Dockerfiles), not from requirements:
# every package under libs/*/src, plus each service's own `src`.
LOCAL_PACKAGES = {"src"} | {
    pkg.name for pkg in (ROOT / "libs").glob("*/src/*") if (pkg / "__init__.py").exists()
}
# Import name -> distribution name, where they differ.
DISTRIBUTION = {
    "yaml": "pyyaml",
    "jwt": "pyjwt",
    "argon2": "argon2-cffi",
    "psycopg": "psycopg",
    "email_validator": "email-validator",
    "prometheus_client": "prometheus-client",
    "pydantic_settings": "pydantic-settings",
    "sklearn": "scikit-learn",
}
# Pulled in by another pinned package the service depends on directly.
PROVIDED_BY = {"pydantic": "fastapi", "starlette": "fastapi"}


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def imported_packages(src: Path) -> set[str]:
    names: set[str] = set()
    for path in src.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
    stdlib = set(sys.stdlib_module_names)
    return {n for n in names if n not in stdlib and n not in LOCAL_PACKAGES}


def pinned(requirements: Path) -> set[str]:
    found = set()
    for line in requirements.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Za-z0-9_.-]+)", line.strip())
        if match and not line.lstrip().startswith("#"):
            found.add(normalise(match.group(1)))
    return found


def missing_for(service: Path) -> list[str]:
    available = pinned(service / "requirements.txt")
    missing = []
    for module in sorted(imported_packages(service / "src")):
        dist = normalise(DISTRIBUTION.get(module, module))
        via = PROVIDED_BY.get(module)
        if dist not in available and not (via and normalise(via) in available):
            missing.append(module)
    return missing


def main(argv: list[str]) -> int:
    names = argv[1:] or sorted(
        p.name
        for p in SERVICES.iterdir()
        if (p / "requirements.txt").is_file() and (p / "src").is_dir()
    )
    failed = False
    for name in names:
        missing = missing_for(SERVICES / name)
        if missing:
            failed = True
            print(f"{name}: imported but not in requirements.txt: {', '.join(missing)}")
        else:
            print(f"{name}: ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
