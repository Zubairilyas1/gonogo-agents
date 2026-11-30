"""Enums and base model shared by every contract."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

CARD_ID_PATTERN = r"^card_[a-z0-9]+$"
EVIDENCE_ID_PATTERN = r"^card_[a-z0-9]+#c\d+$"
URL_PATTERN = r"^https?://\S+$"
VERSION_TAG_PATTERN = r"^[a-z0-9_]+@v\d+$"


class Contract(BaseModel):
    """Base for all contracts: unknown fields are rejected, strings are trimmed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Dimension(StrEnum):
    DEMAND_PAIN = "demand_pain"
    COMPETITION = "competition"
    DIFFERENTIATION = "differentiation"
    FEASIBILITY = "feasibility"
    RISK = "risk"
    LEARNING = "learning"


class Goal(StrEnum):
    STARTUP = "startup"
    PORTFOLIO = "portfolio"
    COURSE_PROJECT = "course_project"


class Compute(StrEnum):
    LAPTOP = "laptop"
    FREE_GPU = "free_gpu"
    PAID = "paid"
