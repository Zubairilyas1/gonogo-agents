"""Shared data contracts for gonogo-agents. Import models from here."""

from .common import Compute, Contract, Dimension, Goal
from .knowledge import EvidenceItem, IdeaCard
from .profile import StudentProfile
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
}

__all__ = [
    "SCHEMA_MODELS",
    "Compute",
    "Contract",
    "Dimension",
    "DimensionScore",
    "EvidenceItem",
    "GateStatus",
    "Gates",
    "Goal",
    "IdeaCard",
    "Sensitivity",
    "Stability",
    "StudentProfile",
    "Thresholds",
    "TraceKind",
    "TraceRecord",
    "Verdict",
    "VerdictLabel",
    "Versions",
    "Weights",
    "WhatIfChange",
]
