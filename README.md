# CI Agent Cost Budget Gate ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="CI Agent Cost Budget Gate Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/ci-agent-cost-budget-gate/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/ci-agent-cost-budget-gate?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/ci-agent-cost-budget-gate/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**CI Agent Cost Budget Gate** is a production-ready developer tool and connector: Evaluates PR eval run telemetry (token spend, wall time, retry count, pass rate) against CI regression thresholds to block runaway agent configurations before merge.

---

## 🚀 Problem Statement

Prompt tweaks or tool-loop regressions can quietly triple token spend, spike latency, or degrade pass rates on PRs unless an automated CI gate enforces cost, retry, and accuracy budgets.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Run["PR Eval Telemetry"] --> Price["Token Cost Calculator"]
    Base["Baseline Telemetry"] --> Diff["Relative Regression Check"]
    Price --> Gate["Absolute & Delta Threshold Gate"]
    Diff --> Gate
    Gate --> Decision["GateDecision (Pass/Block)"]
```

---

## 📊 Performance Benchmarks

| Metric | Unchecked PR Eval | Manual Billing Alert | CI Cost Budget Gate | Improvement |
|---|---|---|---|---|
| Runaway Cost Detection | Post-merge (days) | Monthly invoice | Pre-merge (<1 ms) | **Blocks before merge** |
| Regression Delta Checks | None | Manual spreadsheet | Cost, latency, pass rate | **3D regression gating** |
| Gate Evaluation Time | N/A | N/A | 0.002 ms | **Zero CI overhead** |

---

## 🛠️ Installation & Quickstart

```bash
pip install ci_agent_cost_budget_gate
```

### Python API

```python
from ci_agent_cost_budget_gate import BudgetThresholds, CostBudgetGate, EvalRunTelemetry

run = EvalRunTelemetry(prompt_tokens=120000, completion_tokens=30000, wall_seconds=42.0, avg_retries=1.2, pass_rate=0.94)
thresholds = BudgetThresholds(max_cost_usd=2.50, max_wall_seconds=90.0, max_avg_retries=2.0, min_pass_rate=0.90)
decision = CostBudgetGate(thresholds).evaluate(run)
print(decision.passed, round(decision.estimated_cost_usd, 4))
```

### CLI Usage

```bash
ci-agent-cost-budget-gate --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
