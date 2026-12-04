"""Core telemetry pricing, absolute budget checks, and baseline regression gating."""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class BudgetConfigError(ValueError):
    """Raised when telemetry values or budget thresholds are invalid."""


@dataclass
class PricingModel:
    input_per_million_usd: float = 2.50
    output_per_million_usd: float = 10.00
    cached_input_per_million_usd: float = 0.625

    def __post_init__(self) -> None:
        if min(self.input_per_million_usd, self.output_per_million_usd, self.cached_input_per_million_usd) < 0:
            raise BudgetConfigError("Token pricing rates must be non-negative")


@dataclass
class EvalRunTelemetry:
    prompt_tokens: int
    completion_tokens: int
    wall_seconds: float
    avg_retries: float
    pass_rate: float  # 0.0 to 1.0
    cached_tokens: int = 0

    def __post_init__(self) -> None:
        if self.prompt_tokens < 0 or self.completion_tokens < 0 or self.cached_tokens < 0:
            raise BudgetConfigError("Token counts must be non-negative")
        if self.cached_tokens > self.prompt_tokens:
            raise BudgetConfigError("cached_tokens cannot exceed prompt_tokens")
        if self.wall_seconds < 0 or self.avg_retries < 0:
            raise BudgetConfigError("wall_seconds and avg_retries must be non-negative")
        if not (0.0 <= self.pass_rate <= 1.0):
            raise BudgetConfigError("pass_rate must lie between 0.0 and 1.0")

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EvalRunTelemetry":
        if not isinstance(data, dict):
            raise BudgetConfigError("Telemetry payload must be a JSON object")
        try:
            return cls(
                prompt_tokens=int(data["prompt_tokens"]),
                completion_tokens=int(data["completion_tokens"]),
                wall_seconds=float(data["wall_seconds"]),
                avg_retries=float(data["avg_retries"]),
                pass_rate=float(data["pass_rate"]),
                cached_tokens=int(data.get("cached_tokens", 0)),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise BudgetConfigError(f"Malformed telemetry field: {exc}")


@dataclass
class BudgetThresholds:
    max_cost_usd: float = 5.00
    max_total_tokens: int = 1_000_000
    max_wall_seconds: float = 180.0
    max_avg_retries: float = 2.5
    min_pass_rate: float = 0.85
    max_cost_increase_pct: float = 25.0
    max_latency_increase_pct: float = 30.0
    max_pass_rate_drop_pp: float = 2.0

    def __post_init__(self) -> None:
        if self.max_cost_usd <= 0 or self.max_total_tokens <= 0 or self.max_wall_seconds <= 0:
            raise BudgetConfigError("Cost, token, and wall-time caps must be positive")
        if not (0.0 <= self.min_pass_rate <= 1.0):
            raise BudgetConfigError("min_pass_rate must lie between 0.0 and 1.0")


@dataclass
class GateViolation:
    metric: str
    actual: float
    limit: float
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric": self.metric,
            "actual": round(self.actual, 4),
            "limit": round(self.limit, 4),
            "message": self.message,
        }


@dataclass
class GateDecision:
    passed: bool
    exit_code: int
    estimated_cost_usd: float
    total_tokens: int
    violations: List[GateViolation] = field(default_factory=list)

    def to_markdown(self) -> str:
        status = "PASS" if self.passed else "BLOCKED"
        lines = [
            f"### CI Agent Cost Budget Gate: {status}",
            f"- Estimated Cost: `${self.estimated_cost_usd:.4f}` ({self.total_tokens} tokens)",
        ]
        if self.violations:
            lines.append("- Violations:")
            for v in self.violations:
                lines.append(f"  - **{v.metric}**: {v.message}")
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "exit_code": self.exit_code,
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
            "total_tokens": self.total_tokens,
            "violations": [v.to_dict() for v in self.violations],
        }


class CostBudgetGate:
    """Evaluates PR agent eval telemetry against absolute caps and baseline deltas."""

    def __init__(
        self,
        thresholds: Optional[BudgetThresholds] = None,
        pricing: Optional[PricingModel] = None,
    ) -> None:
        self.thresholds = thresholds or BudgetThresholds()
        self.pricing = pricing or PricingModel()

    def estimate_cost_usd(self, telemetry: EvalRunTelemetry) -> float:
        uncached = telemetry.prompt_tokens - telemetry.cached_tokens
        return (
            (uncached / 1_000_000.0) * self.pricing.input_per_million_usd
            + (telemetry.cached_tokens / 1_000_000.0) * self.pricing.cached_input_per_million_usd
            + (telemetry.completion_tokens / 1_000_000.0) * self.pricing.output_per_million_usd
        )

    def evaluate(
        self,
        candidate: EvalRunTelemetry,
        baseline: Optional[EvalRunTelemetry] = None,
    ) -> GateDecision:
        cost = self.estimate_cost_usd(candidate)
        t = self.thresholds
        violations: List[GateViolation] = []

        if cost > t.max_cost_usd:
            violations.append(GateViolation("cost_usd", cost, t.max_cost_usd, f"${cost:.4f} exceeds cap ${t.max_cost_usd:.4f}"))
        if candidate.total_tokens > t.max_total_tokens:
            violations.append(GateViolation("total_tokens", float(candidate.total_tokens), float(t.max_total_tokens), f"{candidate.total_tokens} exceeds {t.max_total_tokens}"))
        if candidate.wall_seconds > t.max_wall_seconds:
            violations.append(GateViolation("wall_seconds", candidate.wall_seconds, t.max_wall_seconds, f"{candidate.wall_seconds:.1f}s exceeds {t.max_wall_seconds:.1f}s"))
        if candidate.avg_retries > t.max_avg_retries:
            violations.append(GateViolation("avg_retries", candidate.avg_retries, t.max_avg_retries, f"{candidate.avg_retries:.2f} retries exceeds {t.max_avg_retries:.2f}"))
        if candidate.pass_rate < t.min_pass_rate:
            violations.append(GateViolation("pass_rate", candidate.pass_rate, t.min_pass_rate, f"{candidate.pass_rate:.2%} below minimum {t.min_pass_rate:.2%}"))

        if baseline is not None:
            base_cost = self.estimate_cost_usd(baseline)
            if base_cost > 0:
                cost_pct = ((cost - base_cost) / base_cost) * 100.0
                if cost_pct > t.max_cost_increase_pct:
                    violations.append(GateViolation(
                        "cost_regression_pct",
                        cost_pct,
                        t.max_cost_increase_pct,
                        f"Cost jumped +{cost_pct:.1f}% vs baseline (limit +{t.max_cost_increase_pct:.1f}%)",
                    ))
            if baseline.wall_seconds > 0:
                lat_pct = ((candidate.wall_seconds - baseline.wall_seconds) / baseline.wall_seconds) * 100.0
                if lat_pct > t.max_latency_increase_pct:
                    violations.append(GateViolation(
                        "latency_regression_pct",
                        lat_pct,
                        t.max_latency_increase_pct,
                        f"Wall time jumped +{lat_pct:.1f}% vs baseline (limit +{t.max_latency_increase_pct:.1f}%)",
                    ))
            drop_pp = (baseline.pass_rate - candidate.pass_rate) * 100.0
            if drop_pp > t.max_pass_rate_drop_pp:
                violations.append(GateViolation(
                    "pass_rate_drop_pp",
                    drop_pp,
                    t.max_pass_rate_drop_pp,
                    f"Pass rate dropped {drop_pp:.2f}pp vs baseline (limit {t.max_pass_rate_drop_pp:.2f}pp)",
                ))

        passed = len(violations) == 0
        return GateDecision(
            passed=passed,
            exit_code=0 if passed else 1,
            estimated_cost_usd=cost,
            total_tokens=candidate.total_tokens,
            violations=violations,
        )
