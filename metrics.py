"""Metrics collection and aggregation."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean, median

from runner import RunResult


@dataclass
class ConditionMetrics:
    """Aggregated metrics for one experimental condition (baseline or optimized)."""

    label: str
    runs: list[RunResult] = field(default_factory=list)

    @property
    def pass_rate(self) -> float:
        if not self.runs:
            return 0.0
        passed = sum(1 for r in self.runs if r.success)
        return passed / len(self.runs)

    @property
    def avg_input_tokens(self) -> float:
        """Non-cached input tokens only."""
        tokens = [r.input_tokens for r in self.runs if r.success]
        return mean(tokens) if tokens else 0.0

    @property
    def avg_effective_input_tokens(self) -> float:
        """Total input tokens (including cache-read and cache-creation)."""
        tokens = [
            r.input_tokens + r.cache_read_input_tokens + r.cache_creation_input_tokens
            for r in self.runs if r.success
        ]
        return mean(tokens) if tokens else 0.0

    @property
    def avg_output_tokens(self) -> float:
        tokens = [r.output_tokens for r in self.runs if r.success]
        return mean(tokens) if tokens else 0.0

    @property
    def avg_total_tokens(self) -> float:
        return self.avg_input_tokens + self.avg_output_tokens

    @property
    def avg_cost(self) -> float:
        costs = [r.total_cost_usd for r in self.runs if r.success]
        return mean(costs) if costs else 0.0

    @property
    def median_input_tokens(self) -> float:
        tokens = [r.input_tokens for r in self.runs if r.success]
        return median(tokens) if tokens else 0.0

    @property
    def avg_cache_read(self) -> float:
        vals = [r.cache_read_input_tokens for r in self.runs if r.success]
        return mean(vals) if vals else 0.0

    @property
    def avg_cache_creation(self) -> float:
        vals = [r.cache_creation_input_tokens for r in self.runs if r.success]
        return mean(vals) if vals else 0.0


@dataclass
class TechniqueResult:
    """Comparative result for one technique: baseline vs optimized."""

    technique_name: str
    baseline: ConditionMetrics
    optimized: ConditionMetrics
    task_results: dict = field(default_factory=dict)  # task_name -> {baseline_pass, optimized_pass}

    @property
    def token_savings_pct(self) -> float:
        """Savings on effective input tokens (cache-inclusive)."""
        if self.baseline.avg_effective_input_tokens == 0:
            return 0.0
        diff = self.baseline.avg_effective_input_tokens - self.optimized.avg_effective_input_tokens
        return (diff / self.baseline.avg_effective_input_tokens) * 100

    @property
    def cost_savings_pct(self) -> float:
        if self.baseline.avg_cost == 0:
            return 0.0
        diff = self.baseline.avg_cost - self.optimized.avg_cost
        return (diff / self.baseline.avg_cost) * 100

    @property
    def quality_maintained(self) -> bool:
        return self.optimized.pass_rate >= self.baseline.pass_rate * 0.8

    def to_dict(self) -> dict:
        return {
            "technique": self.technique_name,
            "baseline": {
                "avg_input_tokens": self.baseline.avg_input_tokens,
                "avg_effective_input_tokens": self.baseline.avg_effective_input_tokens,
                "avg_output_tokens": self.baseline.avg_output_tokens,
                "avg_cost_usd": self.baseline.avg_cost,
                "pass_rate": self.baseline.pass_rate,
                "runs": len(self.baseline.runs),
                "avg_cache_read": self.baseline.avg_cache_read,
                "avg_cache_creation": self.baseline.avg_cache_creation,
            },
            "optimized": {
                "avg_input_tokens": self.optimized.avg_input_tokens,
                "avg_effective_input_tokens": self.optimized.avg_effective_input_tokens,
                "avg_output_tokens": self.optimized.avg_output_tokens,
                "avg_cost_usd": self.optimized.avg_cost,
                "pass_rate": self.optimized.pass_rate,
                "runs": len(self.optimized.runs),
                "avg_cache_read": self.optimized.avg_cache_read,
                "avg_cache_creation": self.optimized.avg_cache_creation,
            },
            "savings": {
                "token_savings_pct": self.token_savings_pct,
                "cost_savings_pct": self.cost_savings_pct,
                "quality_maintained": self.quality_maintained,
            },
            "task_results": self.task_results,
        }
