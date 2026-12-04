"""CLI for CI Agent Cost Budget Gate."""
import argparse
import json
from pathlib import Path
from typing import List, Optional
from .core import BudgetConfigError, BudgetThresholds, CostBudgetGate, EvalRunTelemetry


_DEFAULT_TELEMETRY = {
    "prompt_tokens": 80000,
    "cached_tokens": 20000,
    "completion_tokens": 15000,
    "wall_seconds": 36.5,
    "avg_retries": 0.8,
    "pass_rate": 0.96,
}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Gate PRs on agent eval cost, latency, retries, and pass rate")
    parser.add_argument("--telemetry-json", help="Path to candidate eval telemetry JSON")
    parser.add_argument("--baseline-json", help="Optional path to baseline eval telemetry JSON")
    parser.add_argument("--max-cost-usd", type=float, default=5.0, help="Maximum allowed USD cost")
    parser.add_argument("--min-pass-rate", type=float, default=0.85, help="Minimum pass rate (0.0-1.0)")
    args = parser.parse_args(argv)

    try:
        cand_raw = (
            json.loads(Path(args.telemetry_json).read_text(encoding="utf-8"))
            if args.telemetry_json
            else _DEFAULT_TELEMETRY
        )
        candidate = EvalRunTelemetry.from_dict(cand_raw)
        baseline = (
            EvalRunTelemetry.from_dict(json.loads(Path(args.baseline_json).read_text(encoding="utf-8")))
            if args.baseline_json
            else None
        )
        gate = CostBudgetGate(BudgetThresholds(max_cost_usd=args.max_cost_usd, min_pass_rate=args.min_pass_rate))
        decision = gate.evaluate(candidate, baseline=baseline)
        print(json.dumps(decision.to_dict(), indent=2))
        return decision.exit_code
    except (BudgetConfigError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"passed": False, "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
