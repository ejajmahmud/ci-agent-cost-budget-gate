"""CI Agent Cost Budget Gate: block runaway agent PRs on cost, latency, and pass rate."""
from .core import (
    BudgetConfigError,
    BudgetThresholds,
    CostBudgetGate,
    EvalRunTelemetry,
    GateDecision,
    GateViolation,
    PricingModel,
)
__version__ = "0.1.0"
