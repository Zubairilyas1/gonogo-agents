"""Workflow per run kind. Validate (Z17), Discover (Z18) and Challenge are added here;
a run whose kind has no workflow yet ends with a clear error instead of fake results."""

from gonogo_contracts import RunKind

from ..engine.workflow import Workflow

REGISTRY: dict[RunKind, Workflow] = {}
