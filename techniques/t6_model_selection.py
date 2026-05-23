"""Technique 6: Model Selection benchmark.

Compares cost and quality across models (sonnet vs haiku) on routine tasks.
Validates that cheaper models maintain quality for simple work.
"""

import tempfile
from pathlib import Path

from metrics import ConditionMetrics, TechniqueResult
from runner import ClaudeRunner
from tasks import BaseTask


def run_model_selection_benchmark(
    tasks: list[BaseTask],
    runner: ClaudeRunner,
    repeats: int,
    workdir,
) -> TechniqueResult:
    baseline = ConditionMetrics(label="sonnet (standard)")
    optimized = ConditionMetrics(label="haiku (cheaper)")
    task_results = {}

    for task in tasks:
        task_passes_baseline = 0
        task_passes_optimized = 0

        for rep in range(repeats):
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                task.setup(tmp)

                # Sonnet (baseline)
                result = runner.run(task.get_prompt(), cwd=tmp, model="sonnet")
                baseline.runs.append(result)
                if result.success and task.validate(result.response_text, tmp):
                    task_passes_baseline += 1

            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                task.setup(tmp)

                # Haiku (optimized - cheaper)
                result = runner.run(task.get_prompt(), cwd=tmp, model="haiku")
                optimized.runs.append(result)
                if result.success and task.validate(result.response_text, tmp):
                    task_passes_optimized += 1

        task_results[task.name] = {
            "baseline_passes": task_passes_baseline,
            "optimized_passes": task_passes_optimized,
            "total_runs": repeats,
        }

    return TechniqueResult(
        technique_name="Model Selection",
        baseline=baseline,
        optimized=optimized,
        task_results=task_results,
    )
