"""Technique 2: CLAUDE.md Optimization benchmark.

Compares verbose CLAUDE.md (~2000 tokens) vs compressed (~500 tokens).
Same tasks, different instruction density.
"""

import tempfile
from pathlib import Path

from metrics import ConditionMetrics, TechniqueResult
from runner import ClaudeRunner
from tasks import BaseTask

VERBOSE_CLAUDEMD = """\
# Project Instructions

## Overview and Purpose

This is a Python project that contains various utility functions and modules.
The project follows standard Python coding conventions and best practices.
All code should be well-documented and include type hints where appropriate.

## Code Style and Formatting

- Use 4 spaces for indentation (never tabs)
- Maximum line length is 88 characters (following Black formatter conventions)
- Use double quotes for strings unless single quotes avoid escaping
- Add a blank line between function definitions
- Use descriptive variable names that clearly communicate intent

## Testing Requirements

- All functions should have corresponding unit tests
- Use pytest as the testing framework
- Tests should follow the Arrange-Act-Assert pattern
- Mock external dependencies in unit tests
- Aim for at least 80% code coverage

## Documentation Standards

- All public functions must have docstrings following Google style
- Include type annotations for all function parameters and return values
- Document any exceptions that may be raised
- Add inline comments for complex logic that isn't immediately obvious

## Error Handling

- Use specific exception types rather than bare except clauses
- Always include meaningful error messages in exceptions
- Log errors at appropriate severity levels
- Clean up resources in finally blocks

## Version Control

- Write clear, concise commit messages in imperative mood
- Keep commits focused on a single logical change
- Reference issue numbers in commit messages when applicable
"""

COMPRESSED_CLAUDEMD = """\
# Project

Python utils. Style: black (88 cols), pytest (AAA), google docstrings, type hints.
"""


def run_claudemd_optimization_benchmark(
    tasks: list[BaseTask],
    runner: ClaudeRunner,
    repeats: int,
    workdir,
) -> TechniqueResult:
    baseline = ConditionMetrics(label="verbose CLAUDE.md (~2000 tokens)")
    optimized = ConditionMetrics(label="compressed CLAUDE.md (~500 tokens)")
    task_results = {}

    for task in tasks:
        task_passes_baseline = 0
        task_passes_optimized = 0

        for rep in range(repeats):
            # --- Verbose CLAUDE.md ---
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                task.setup(tmp)
                claude_dir = tmp / ".claude"
                claude_dir.mkdir()
                (claude_dir / "CLAUDE.md").write_text(VERBOSE_CLAUDEMD)

                result = runner.run(task.get_prompt(), cwd=tmp, model="sonnet")
                baseline.runs.append(result)
                if result.success and task.validate(result.response_text, tmp):
                    task_passes_baseline += 1

            # --- Compressed CLAUDE.md ---
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                task.setup(tmp)
                claude_dir = tmp / ".claude"
                claude_dir.mkdir()
                (claude_dir / "CLAUDE.md").write_text(COMPRESSED_CLAUDEMD)

                result = runner.run(task.get_prompt(), cwd=tmp, model="sonnet")
                optimized.runs.append(result)
                if result.success and task.validate(result.response_text, tmp):
                    task_passes_optimized += 1

        task_results[task.name] = {
            "baseline_passes": task_passes_baseline,
            "optimized_passes": task_passes_optimized,
            "total_runs": repeats,
        }

    return TechniqueResult(
        technique_name="CLAUDE.md Optimization",
        baseline=baseline,
        optimized=optimized,
        task_results=task_results,
    )
