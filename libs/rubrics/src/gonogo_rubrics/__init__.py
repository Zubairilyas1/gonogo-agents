"""Versioned scoring rubrics (rubrics/<dimension>@v<N>.yaml): model and loader.

One rubric per dimension says what each score 0-5 means, which computed features the
scorer may use, and shows a worked example for every level. Scorers (S20), the
fine-tuning data (S21) and the prompt/rubric registry (S26) all read them through here.
"""

from .rubric import (
    FEATURES,
    OUTPUT_SCHEMA,
    Example,
    ExpectedScore,
    Rubric,
    RubricError,
    default_rubrics_dir,
    latest_rubrics,
    load_rubric,
)

__all__ = [
    "FEATURES",
    "OUTPUT_SCHEMA",
    "Example",
    "ExpectedScore",
    "Rubric",
    "RubricError",
    "default_rubrics_dir",
    "latest_rubrics",
    "load_rubric",
]
