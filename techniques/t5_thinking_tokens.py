"""Technique 5: Thinking Token Management benchmark.

Compares token usage at different effort levels (low/medium/high).
Measures thinking tokens saved on routine tasks without quality loss.
"""

import tempfile
from pathlib import Path

from metrics import ConditionMetrics, TechniqueResult
from runner import ClaudeRunner
from tasks import BaseTask


def run_thinking_tokens_benchmark(
    tasks: list[BaseTask],
    runner: ClaudeRunner,
    repeats: int,
    workdir,
) -> TechniqueResult:
    baseline = ConditionMetrics(label="effort=high (max thinking)")
    optimized = ConditionMetrics(label="effort=low (minimal thinking)")
    task_results = {}

    for task in tasks:
        task_passes_baseline = 0
        task_passes_optimized = 0

        for rep in range(repeats):
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                task.setup(tmp)

                # High effort (baseline)
                result = runner.run(
                    task.get_prompt(), cwd=tmp, model="sonnet", effort="high"
                )
                baseline.runs.append(result)
                if result.success and task.validate(result.response_text, tmp):
                    task_passes_baseline += 1

            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                task.setup(tmp)

                # Low effort (optimized)
                result = runner.run(
                    task.get_prompt(), cwd=tmp, model="sonnet", effort="low"
                )
                optimized.runs.append(result)
                if result.success and task.validate(result.response_text, tmp):
                    task_passes_optimized += 1

        task_results[task.name] = {
            "baseline_passes": task_passes_baseline,
            "optimized_passes": task_passes_optimized,
            "total_runs": repeats,
        }

    return TechniqueResult(
        technique_name="Thinking Token Management",
        baseline=baseline,
        optimized=optimized,
        task_results=task_results,
    )
