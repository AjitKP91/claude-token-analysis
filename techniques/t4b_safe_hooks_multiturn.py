"""Technique 4b: Safe Hooks — Multi-Turn benchmark.

Multi-turn test where verbose command output from turn 1 enters the conversation
context for turn 2. With hooks, that output is stripped → less context → fewer tokens.
"""

import tempfile
import uuid
import json
import stat
from pathlib import Path

from metrics import ConditionMetrics, TechniqueResult
from runner import ClaudeRunner, RunResult


# A script that produces A LOT of verbose output (simulates npm install / large test suite)
VERBOSE_BUILD_SCRIPT = '''\
#!/usr/bin/env python3
"""Simulates a verbose build + test process with tons of output."""
import sys
import time

# ANSI colors
G = "\\033[32m"
R = "\\033[31m"
Y = "\\033[33m"
B = "\\033[34m"
BOLD = "\\033[1m"
RST = "\\033[0m"

print(f"{BOLD}=== Installing dependencies ==={RST}")
deps = [
    "requests==2.31.0", "flask==3.0.0", "sqlalchemy==2.0.23",
    "pytest==7.4.3", "black==23.12.0", "mypy==1.7.1",
    "pydantic==2.5.2", "uvicorn==0.24.0", "httpx==0.25.2",
    "celery==5.3.6", "redis==5.0.1", "boto3==1.33.6",
    "numpy==1.26.2", "pandas==2.1.4", "scipy==1.11.4",
]
for i, dep in enumerate(deps, 1):
    pct = int(i / len(deps) * 100)
    bar = "█" * (pct // 5) + "░" * (20 - pct // 5)
    print(f"\\r  {B}[{bar}]{RST} {pct}% Installing {dep}...", end="")
    print()

print(f"\\n{G}✓ Installed {len(deps)} packages{RST}\\n")

print(f"{BOLD}=== Running linter ==={RST}")
for f in ["app/main.py", "app/config.py", "app/database.py", "app/routes.py",
          "app/models.py", "app/handlers/user_handler.py",
          "app/handlers/product_handler.py", "app/handlers/order_handler.py",
          "app/services/user_service.py", "app/services/product_service.py",
          "app/services/order_service.py"]:
    print(f"  {G}✓{RST} {f} — no issues")

print(f"\\n{G}All files pass linting.{RST}\\n")

print(f"{BOLD}=== Running type checker ==={RST}")
for f in ["app/main.py", "app/config.py", "app/database.py", "app/routes.py",
          "app/models.py"]:
    print(f"  {G}✓{RST} {f} — types OK")
print(f"  {Y}⚠{RST} app/services/order_service.py:14 — Incompatible comparison")
print(f"  {Y}⚠{RST} app/services/order_service.py:15 — Unreachable branch detected")
print(f"\\n{Y}Found 2 type warnings.{RST}\\n")

print(f"{BOLD}=== Running tests ==={RST}")
tests = [
    ("test_config.py::test_load_defaults", True),
    ("test_config.py::test_env_override", True),
    ("test_database.py::test_connect", True),
    ("test_database.py::test_transaction_commit", True),
    ("test_database.py::test_transaction_rollback", True),
    ("test_user_service.py::test_get_all", True),
    ("test_user_service.py::test_create", True),
    ("test_product_service.py::test_get_all", True),
    ("test_product_service.py::test_get_by_id", True),
    ("test_order_service.py::test_create_order_valid", True),
    ("test_order_service.py::test_reject_insufficient_stock", False),
    ("test_order_service.py::test_get_order", True),
    ("test_routes.py::test_register", True),
    ("test_models.py::test_order_total", True),
    ("test_models.py::test_user_to_dict", True),
]

passed = 0
failed = 0
for test_name, passes in tests:
    if passes:
        print(f"  {G}PASS{RST} {test_name}")
        passed += 1
    else:
        print(f"  {R}FAIL{RST} {test_name}")
        print(f"        AssertionError: Expected ValueError for quantity > stock")
        print(f"        But order was created successfully (stock validation inverted)")
        print(f"        File: app/services/order_service.py, line 18")
        print(f"        Condition: `product.stock > item[\\"quantity\\"]` should be `<`")
        failed += 1

print(f"\\n{BOLD}Results: {G}{passed} passed{RST}, {R}{failed} failed{RST}")
print(f"\\n{BOLD}=== Build Summary ==={RST}")
print(f"  Dependencies: {len(deps)} installed")
print(f"  Linting: all passed")
print(f"  Type check: 2 warnings in order_service.py")
print(f"  Tests: {passed}/{passed+failed} passed, 1 FAILURE in stock validation")

sys.exit(1 if failed else 0)
'''

HOOK_SCRIPT = '''\
#!/usr/bin/env python3
"""PostToolUse hook: strips ANSI, progress bars, deduplicates patterns."""
import sys
import re
import json

ANSI_RE = re.compile(r'\\033\\[[0-9;]*m')
PROGRESS_RE = re.compile(r'.*[█░]+.*')
INSTALL_RE = re.compile(r'^\\s*.*Installing .*\\.\\.\\.$')


def clean(text: str) -> str:
    text = ANSI_RE.sub('', text)
    lines = text.split('\\n')
    cleaned = []
    install_count = 0
    prev_blank = False

    for line in lines:
        if PROGRESS_RE.match(line):
            continue
        if INSTALL_RE.match(line):
            install_count += 1
            continue
        if line.strip() == '':
            if prev_blank:
                continue
            prev_blank = True
        else:
            prev_blank = False
        cleaned.append(line)

    if install_count > 0:
        # Insert summary after "Installing dependencies" header
        idx = next((i for i, l in enumerate(cleaned) if 'dependencies' in l.lower()), 0)
        cleaned.insert(idx + 1, f"  [{install_count} packages installed]")

    return '\\n'.join(cleaned)


def main():
    event = json.load(sys.stdin)
    if event.get("tool_name") != "Bash":
        print(json.dumps({"decision": "no_change"}))
        return

    tool_result = event.get("tool_result", {})
    stdout = tool_result.get("stdout", "")
    if not stdout or len(stdout) < 200:
        print(json.dumps({"decision": "no_change"}))
        return

    cleaned = clean(stdout)
    if len(cleaned) < len(stdout) * 0.9:
        result = {**tool_result, "stdout": cleaned}
        print(json.dumps({"decision": "replace", "tool_result": result}))
    else:
        print(json.dumps({"decision": "no_change"}))


if __name__ == "__main__":
    main()
'''

SETTINGS_WITH_HOOKS = {
    "hooks": {
        "PostToolUse": [
            {
                "matcher": "Bash",
                "hooks": [
                    {
                        "type": "command",
                        "command": "python3 .claude/hooks/clean_output.py",
                    }
                ],
            }
        ]
    }
}


def run_safe_hooks_multiturn_benchmark(
    tasks: list,
    runner: ClaudeRunner,
    repeats: int,
    workdir,
) -> TechniqueResult:
    """Multi-turn: Run verbose build → ask about results → measure context cost."""

    baseline = ConditionMetrics(label="no hooks (raw verbose output in context)")
    optimized = ConditionMetrics(label="with output-cleaning hook")
    task_results = {}

    prompt_1 = "Run `python3 build.py` to see the current project status."
    prompt_2 = (
        "Based on the build output, what specific bug was found? "
        "Which file and line? What's the fix? Be precise and concise."
    )

    def validate_response(response: str) -> bool:
        text = response.lower()
        has_file = "order_service" in text
        has_issue = "stock" in text or "quantity" in text or "comparison" in text
        has_fix = ("<" in text or "invert" in text or "should be" in text
                   or "greater" in text or "less" in text)
        return has_file and has_issue

    for rep in range(repeats):
        # --- Baseline: No hooks ---
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "build.py").write_text(VERBOSE_BUILD_SCRIPT)
            (tmp / "build.py").chmod(stat.S_IRWXU)

            sid = str(uuid.uuid4())

            r1 = runner.run(
                prompt_1, cwd=tmp, model="sonnet",
                session_id=sid, skip_permissions=True,
            )
            r2 = runner.run(
                prompt_2, cwd=tmp, model="sonnet",
                resume_session=sid, skip_permissions=True,
            )

            combined = RunResult(
                input_tokens=r1.input_tokens + r2.input_tokens,
                output_tokens=r1.output_tokens + r2.output_tokens,
                cache_read_input_tokens=r1.cache_read_input_tokens + r2.cache_read_input_tokens,
                cache_creation_input_tokens=r1.cache_creation_input_tokens + r2.cache_creation_input_tokens,
                total_cost_usd=r1.total_cost_usd + r2.total_cost_usd,
                duration_ms=r1.duration_ms + r2.duration_ms,
                model=r1.model,
                session_id=sid,
                response_text=r2.response_text,
                success=r1.success and r2.success,
            )
            baseline.runs.append(combined)

        # --- Optimized: With hooks ---
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "build.py").write_text(VERBOSE_BUILD_SCRIPT)
            (tmp / "build.py").chmod(stat.S_IRWXU)

            # Set up hooks
            claude_dir = tmp / ".claude"
            claude_dir.mkdir()
            hooks_dir = claude_dir / "hooks"
            hooks_dir.mkdir()
            (hooks_dir / "clean_output.py").write_text(HOOK_SCRIPT)
            (hooks_dir / "clean_output.py").chmod(stat.S_IRWXU)
            (claude_dir / "settings.local.json").write_text(
                json.dumps(SETTINGS_WITH_HOOKS, indent=2)
            )

            sid = str(uuid.uuid4())

            r1 = runner.run(
                prompt_1, cwd=tmp, model="sonnet",
                session_id=sid, skip_permissions=True,
            )
            r2 = runner.run(
                prompt_2, cwd=tmp, model="sonnet",
                resume_session=sid, skip_permissions=True,
            )

            combined = RunResult(
                input_tokens=r1.input_tokens + r2.input_tokens,
                output_tokens=r1.output_tokens + r2.output_tokens,
                cache_read_input_tokens=r1.cache_read_input_tokens + r2.cache_read_input_tokens,
                cache_creation_input_tokens=r1.cache_creation_input_tokens + r2.cache_creation_input_tokens,
                total_cost_usd=r1.total_cost_usd + r2.total_cost_usd,
                duration_ms=r1.duration_ms + r2.duration_ms,
                model=r1.model,
                session_id=sid,
                response_text=r2.response_text,
                success=r1.success and r2.success,
            )
            optimized.runs.append(combined)

    baseline_passes = sum(1 for r in baseline.runs if r.success and validate_response(r.response_text))
    optimized_passes = sum(1 for r in optimized.runs if r.success and validate_response(r.response_text))

    task_results["build_diagnose_multiturn"] = {
        "baseline_passes": baseline_passes,
        "optimized_passes": optimized_passes,
        "total_runs": repeats,
    }

    return TechniqueResult(
        technique_name="Safe Hooks (Multi-Turn)",
        baseline=baseline,
        optimized=optimized,
        task_results=task_results,
    )
