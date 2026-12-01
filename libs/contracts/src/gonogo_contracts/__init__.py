"""Shared data contracts for gonogo-agents. Import models from here."""

from .common import Compute, Contract, Dimension, Goal
from .knowledge import EvidenceItem, IdeaCard
from .profile import StudentProfile
from .runs import (
    MAX_IDEA_TEXT,
    ChallengeInput,
    DiscoverInput,
    PendingApproval,
    RunAnswer,
    RunApproval,
    RunEvent,
    RunEventType,
    RunKind,
    RunState,
    RunStatus,
    StartRun,
    ValidateInput,
)
from .scoring import DimensionScore
from .trace import TraceKind, TraceRecord
from .verdict import (
    Gates,
    GateStatus,
    Sensitivity,
    Stability,
    Thresholds,
    Verdict,
    VerdictLabel,
    Versions,
    Weights,
    WhatIfChange,
)

# Models exported as JSON Schema files (see scripts/export_schemas.py).
SCHEMA_MODELS: dict[str, type[Contract]] = {
    "idea_card": IdeaCard,
    "student_profile": StudentProfile,
    "evidence_item": EvidenceItem,
    "dimension_score": DimensionScore,
    "verdict": Verdict,
    "trace_record": TraceRecord,
    "start_run": StartRun,
    "run_status": RunStatus,
    "run_event": RunEvent,
}

__all__ = [
    "SCHEMA_MODELS",
    "MAX_IDEA_TEXT",
    "ChallengeInput",
    "Compute",
    "Contract",
    "Dimension",
    "DimensionScore",
    "DiscoverInput",
    "EvidenceItem",
    "GateStatus",
    "Gates",
    "Goal",
    "IdeaCard",
    "PendingApproval",
    "RunAnswer",
    "RunApproval",
    "RunEvent",
    "RunEventType",
    "RunKind",
    "RunState",
    "RunStatus",
    "Sensitivity",
    "Stability",
    "StartRun",
    "StudentProfile",
    "Thresholds",
    "TraceKind",
    "TraceRecord",
    "ValidateInput",
    "Verdict",
    "VerdictLabel",
    "Versions",
    "Weights",
    "WhatIfChange",
]
