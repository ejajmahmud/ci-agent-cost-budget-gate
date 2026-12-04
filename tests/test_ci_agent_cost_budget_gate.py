import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from ci_agent_cost_budget_gate import (
    BudgetConfigError,
    BudgetThresholds,
    CostBudgetGate,
    EvalRunTelemetry,
)
from ci_agent_cost_budget_gate.cli import main


class TestCiAgentCostBudgetGate(unittest.TestCase):
    def test_passes_within_budget_with_cached_discount(self):
        run = EvalRunTelemetry(
            prompt_tokens=200_000,
            cached_tokens=100_000,
            completion_tokens=20_000,
            wall_seconds=45.0,
            avg_retries=1.0,
            pass_rate=0.95,
        )
        decision = CostBudgetGate().evaluate(run)
        self.assertTrue(decision.passed)
        self.assertEqual(decision.exit_code, 0)
        # 100k*2.5/1M + 100k*0.625/1M + 20k*10/1M = 0.25 + 0.0625 + 0.20 = 0.5125
        self.assertAlmostEqual(decision.estimated_cost_usd, 0.5125, places=6)

    def test_blocks_absolute_and_baseline_regressions(self):
        baseline = EvalRunTelemetry(100_000, 10_000, 30.0, 0.5, 0.96)
        candidate = EvalRunTelemetry(250_000, 40_000, 60.0, 3.2, 0.80)
        gate = CostBudgetGate(BudgetThresholds(max_cost_usd=1.0, max_avg_retries=2.0, min_pass_rate=0.90))
        decision = gate.evaluate(candidate, baseline=baseline)
        self.assertFalse(decision.passed)
        self.assertEqual(decision.exit_code, 1)
        metrics = {v.metric for v in decision.violations}
        self.assertEqual(
            metrics,
            {"cost_usd", "avg_retries", "pass_rate", "cost_regression_pct", "latency_regression_pct", "pass_rate_drop_pp"},
        )
        self.assertIn("BLOCKED", decision.to_markdown())

    def test_rejects_invalid_telemetry_and_thresholds(self):
        with self.assertRaises(BudgetConfigError):
            EvalRunTelemetry(prompt_tokens=10, cached_tokens=20, completion_tokens=5, wall_seconds=1.0, avg_retries=0.0, pass_rate=0.9)
        with self.assertRaises(BudgetConfigError):
            EvalRunTelemetry(prompt_tokens=10, completion_tokens=5, wall_seconds=1.0, avg_retries=0.0, pass_rate=1.5)
        with self.assertRaises(BudgetConfigError):
            BudgetThresholds(max_cost_usd=-1.0)

    def test_cli_default_and_blocked_pr_json(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main([])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(buf.getvalue())["passed"])

        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp) / "eval.json"
            tpath.write_text(json.dumps({
                "prompt_tokens": 500_000,
                "completion_tokens": 200_000,
                "wall_seconds": 50.0,
                "avg_retries": 1.0,
                "pass_rate": 0.92,
            }), encoding="utf-8")
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = main(["--telemetry-json", str(tpath), "--max-cost-usd", "1.0"])
            self.assertEqual(rc2, 1)
            self.assertFalse(json.loads(buf2.getvalue())["passed"])


if __name__ == "__main__":
    unittest.main()
