"""Technique 1: Prompt Caching benchmark.

Tests that sequential calls within 5-minute window get cache hits,
reducing input token cost by ~90%.
"""

import time

from metrics import ConditionMetrics, TechniqueResult
from runner import ClaudeRunner, RunResult
from tasks import BaseTask


def run_prompt_caching_benchmark(
    tasks: list[BaseTask],
    runner: ClaudeRunner,
    repeats: int,
    workdir,
) -> TechniqueResult:
    """Run same task 3x rapidly — first call is baseline, subsequent are optimized (cached)."""
    from pathlib import Path
    import tempfile

    baseline = ConditionMetrics(label="first_call (cold cache)")
    optimized = ConditionMetrics(label="subsequent_calls (warm cache)")
    task_results = {}

    for task in tasks:
        task_passes_baseline = 0
        task_passes_optimized = 0

        for rep in range(repeats):
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                task.setup(tmp)

                prompt = task.get_prompt()

                # Call 1: cold cache (baseline)
                result1 = runner.run(prompt, cwd=tmp, model="sonnet")
                baseline.runs.append(result1)
                if result1.success and task.validate(result1.response_text, tmp):
                    task_passes_baseline += 1

                # Brief pause (stay within cache TTL)
                time.sleep(3)

                # Call 2: warm cache (optimized)
                result2 = runner.run(prompt, cwd=tmp, model="sonnet")
                optimized.runs.append(result2)
                if result2.success and task.validate(result2.response_text, tmp):
                    task_passes_optimized += 1

                # Call 3: warm cache (optimized)
                time.sleep(3)
                result3 = runner.run(prompt, cwd=tmp, model="sonnet")
                optimized.runs.append(result3)
                if result3.success and task.validate(result3.response_text, tmp):
                    task_passes_optimized += 1

        task_results[task.name] = {
            "baseline_passes": task_passes_baseline,
            "optimized_passes": task_passes_optimized,
            "baseline_runs": repeats,
            "optimized_runs": repeats * 2,
        }

    return TechniqueResult(
        technique_name="Prompt Caching",
        baseline=baseline,
        optimized=optimized,
        task_results=task_results,
    )
