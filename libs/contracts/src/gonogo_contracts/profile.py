"""Student profile contract (M2)."""

from pydantic import Field

from .common import Compute, Contract, Goal


class StudentProfile(Contract):
    user_id: str = Field(min_length=1)
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = Field(gt=0, le=80)
    weeks_available: int = Field(ge=1, le=52)
    team_size: int = Field(ge=1, le=10)
    compute: Compute
    goal: Goal
    interests: list[str] = Field(default_factory=list)

    @property
    def total_hours(self) -> float:
        """Hours the whole team can spend on the project."""
        return self.hours_per_week * self.weeks_available * self.team_size
