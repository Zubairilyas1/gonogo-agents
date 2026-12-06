"""Run the offline S21 questionnaire from the repository root."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "jobs" / "finetune"))
    from src.manual_label import main

    raise SystemExit(main())
