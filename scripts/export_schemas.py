"""Write JSON Schema files for the shared contracts.

Usage:  python scripts/export_schemas.py           # write files
        python scripts/export_schemas.py --check   # exit 1 if files are out of date
"""

import json
import sys
from pathlib import Path

from gonogo_contracts import SCHEMA_MODELS

OUT_DIR = Path(__file__).resolve().parents[1] / "libs" / "contracts" / "schemas"


def render(name: str) -> str:
    schema = SCHEMA_MODELS[name].model_json_schema()
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main(check: bool) -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stale = []
    for name in SCHEMA_MODELS:
        path = OUT_DIR / f"{name}.json"
        content = render(name)
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(path.name)
        else:
            path.write_text(content, encoding="utf-8", newline="\n")
    if stale:
        print(f"Out of date: {', '.join(stale)}. Run python scripts/export_schemas.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(check="--check" in sys.argv))
