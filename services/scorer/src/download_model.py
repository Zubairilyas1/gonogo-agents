"""Init-container download: require HTTPS, GGUF magic and the published SHA256."""

import argparse
import hashlib
import os
import re
import time
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit


def verified(path: Path, expected: str) -> bool:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            return False
        stream.seek(0)
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == expected


def download(url: str, expected: str, target: Path, max_bytes: int = 2_000_000_000) -> None:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("a public HTTPS model URL without credentials is required")
    if re.fullmatch(r"[0-9a-f]{64}", expected) is None or max_bytes < 4:
        raise ValueError("a lowercase SHA256 and a positive size cap are required")
    if target.exists():
        if verified(target, expected):
            return
        raise ValueError("existing model is invalid; refusing to overwrite it")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + "." + uuid.uuid4().hex + ".part")
    try:
        deadline = time.monotonic() + 7200
        total = 0
        with urllib.request.urlopen(url, timeout=30) as response, partial.open("xb") as stream:
            if urlsplit(response.url).scheme != "https":
                raise ValueError("refusing a non-HTTPS redirect")
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > max_bytes or time.monotonic() > deadline:
                    raise ValueError("model download exceeded size/time limit")
                stream.write(chunk)
        if not verified(partial, expected):
            raise ValueError("model checksum or GGUF signature mismatch")
        partial.rename(target)
    finally:
        partial.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=os.getenv("SCORER_MODEL_URL", ""))
    parser.add_argument("--sha256", default=os.getenv("SCORER_MODEL_SHA256", ""))
    parser.add_argument("--out", type=Path, default=Path("/models/scorer.gguf"))
    args = parser.parse_args()
    try:
        download(args.url, args.sha256, args.out)
        print("GGUF verified and ready.")
        return 0
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Model download failed ({type(exc).__name__}); check artifact URL/hash.\n")


if __name__ == "__main__":
    raise SystemExit(main())
