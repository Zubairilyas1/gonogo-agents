"""Copy config files into their Kubernetes ConfigMaps so the two never drift.

The config file stays the single source of truth (tests read it directly); the
manifest gets an identical copy plus a checksum annotation that restarts the pods
when the rules change.

Usage:  python scripts/sync_configmaps.py           # rewrite manifests
        python scripts/sync_configmaps.py --check   # exit 1 if a manifest is out of date
"""

import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (ConfigMap name, namespace, source file, key in the ConfigMap, manifest)
CONFIGMAPS = [
    ("verdict-config", "idea-validator", "config/verdict.yaml", "verdict.yaml", "k8s/verdict.yaml"),
    ("budgets", "idea-validator", "config/budgets.yaml", "budgets.yaml", "k8s/base/budgets.yaml"),
]


def render_configmap(name: str, namespace: str, key: str, content: str) -> str:
    body = "".join(f"    {line}\n" if line.strip() else "\n" for line in content.splitlines())
    return (
        "apiVersion: v1\n"
        "kind: ConfigMap\n"
        "metadata:\n"
        f"  name: {name}\n"
        f"  namespace: {namespace}\n"
        "  labels:\n"
        "    app.kubernetes.io/part-of: gonogo-agents\n"
        "data:\n"
        f"  {key}: |\n"
        f"{body}"
    )


def sync(manifest: str, name: str, namespace: str, key: str, content: str) -> str:
    begin = f"# BEGIN {name} (generated, do not edit by hand)\n"
    end = f"# END {name}\n"
    block = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.DOTALL)
    if not block.search(manifest):
        raise SystemExit(f"markers for {name} not found")
    rendered = begin + render_configmap(name, namespace, key, content) + end
    manifest = block.sub(lambda _: rendered, manifest)
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
    return re.sub(rf'(checksum/{re.escape(name)}: )"[^"]*"', rf'\g<1>"{digest}"', manifest)


def main(check: bool) -> int:
    stale = []
    for name, namespace, source, key, target in CONFIGMAPS:
        content = (ROOT / source).read_text(encoding="utf-8")
        path = ROOT / target
        current = path.read_text(encoding="utf-8")
        updated = sync(current, name, namespace, key, content)
        if updated != current:
            if check:
                stale.append(target)
            else:
                path.write_text(updated, encoding="utf-8", newline="\n")
    if stale:
        print(f"Out of date: {', '.join(stale)}. Run python scripts/sync_configmaps.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(check="--check" in sys.argv))
