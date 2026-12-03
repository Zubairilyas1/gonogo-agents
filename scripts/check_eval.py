"""Compare an evaluation result with the stored baseline (nightly Jenkins stage).

Fails (exit 1) when any metric drops below its baseline by more than the allowed
tolerance, so a change that makes verdicts worse cannot pass the pipeline.

    python scripts/check_eval.py eval/results/latest.json eval/baseline.json

Baseline format:
    {"metrics": {"agreement": 0.75, "go_precision": 0.8}, "tolerance": 0.02}
Result format:
    {"metrics": {"agreement": 0.78, "go_precision": 0.81}}
Metrics are higher-is-better; a metric missing from the result counts as a failure.
"""

import json
import sys
from pathlib import Path


def compare(result: dict[str, float], baseline: dict[str, float], tolerance: float) -> list[str]:
    problems = []
    for name, floor in sorted(baseline.items()):
        value = result.get(name)
        if value is None:
            problems.append(f"{name}: missing from the result")
        elif value < floor - tolerance:
            problems.append(f"{name}: {value:.3f} < baseline {floor:.3f} - {tolerance:.3f}")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    result = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    baseline = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
    problems = compare(
        result.get("metrics", {}), baseline["metrics"], float(baseline.get("tolerance", 0.0))
    )
    for name, value in sorted(result.get("metrics", {}).items()):
        print(f"{name}: {value:.3f} (baseline {baseline['metrics'].get(name, float('nan')):.3f})")
    if problems:
        print("evaluation regressed:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("evaluation at or above baseline")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
