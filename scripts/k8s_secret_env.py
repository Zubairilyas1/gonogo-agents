"""Print the env file for the gonogo-secrets Secret (used by scripts/kind_up.sh).

Values come from the given .env file when present; missing ones get a fresh random
development value. Output goes to stdout so nothing secret is written to the repo.

    python scripts/k8s_secret_env.py .env > /tmp/secret.env
"""

import secrets
import sys
from pathlib import Path

KEYS = {
    "POSTGRES_USER": "gonogo",
    "POSTGRES_PASSWORD": None,  # None = generate
    "KB_POSTGRES_USER": "gonogo_kb",
    "KB_POSTGRES_PASSWORD": None,
    "JWT_SECRET": None,
    "HOSTED_MODEL_API_KEY": "",
}


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def main() -> None:
    env = read_env(Path(sys.argv[1])) if len(sys.argv) > 1 else {}
    for key, default in KEYS.items():
        value = env.get(key) or default
        if value is None:
            value = secrets.token_urlsafe(32)
        print(f"{key}={value}")


if __name__ == "__main__":
    main()
