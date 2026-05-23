"""Technique 4: Safe Hooks benchmark.

Tests PostToolUse hooks that strip ANSI codes, progress bars, and duplicate lines.
Measures token savings from cleaned tool output.
"""

import tempfile
import json
from pathlib import Path

from metrics import ConditionMetrics, TechniqueResult
from runner import ClaudeRunner
from tasks import BaseTask

# A script that produces verbose, ANSI-heavy output
BUILD_SCRIPT = """\
#!/usr/bin/env python3
import sys

# Simulate ANSI-heavy build output
colors = {
    'green': '\\033[32m',
    'red': '\\033[31m',
    'yellow': '\\033[33m',
    'blue': '\\033[34m',
    'reset': '\\033[0m',
    'bold': '\\033[1m',
}

print(f"{colors['bold']}Starting build...{colors['reset']}")
print()

# Progress bars
for i in range(1, 6):
    pct = i * 20
    bar = '█' * (pct // 5) + '░' * (20 - pct // 5)
    print(f"\\r{colors['blue']}Building [{bar}] {pct}%{colors['reset']}", end='')
    if i < 5:
        print()

print()
print()

# Compile messages (repeated pattern)
modules = ['auth', 'database', 'api', 'utils', 'models', 'views', 'routes', 'middleware']
for mod in modules:
    print(f"{colors['green']}✓{colors['reset']} Compiled src/{mod}.py")

print()
print(f"{colors['yellow']}⚠ Warning: deprecated function 'old_handler' in src/routes.py:42{colors['reset']}")
print()

# Repeated download lines
for i in range(1, 11):
    print(f"  Downloading dependency {i}/10... done")

print()
print(f"{colors['bold']}{colors['green']}Build succeeded!{colors['reset']}")
print(f"  {len(modules)} modules compiled in 4.2s")
print(f"  1 warning")
sys.exit(0)
"""

HOOK_SCRIPT = """\
#!/usr/bin/env python3
\"\"\"PostToolUse hook: strips ANSI codes, progress bars, and deduplicates lines.\"\"\"

import sys
import re
import json

ANSI_PATTERN = re.compile(r'\\033\\[[0-9;]*m')
PROGRESS_PATTERN = re.compile(r'.*[█░▓▒]+.*|.*\\[=+>?\\s*\\].*|.*\\d+%.*\\r')
DOWNLOAD_PATTERN = re.compile(r'^\\s*Downloading dependency \\d+/\\d+')


def clean_output(text: str) -> str:
    # Strip ANSI escape codes
    text = ANSI_PATTERN.sub('', text)

    lines = text.split('\\n')
    cleaned = []
    download_count = 0

    for line in lines:
        # Skip progress bars
        if PROGRESS_PATTERN.match(line) and '█' in line:
            continue
        # Deduplicate download lines
        if DOWNLOAD_PATTERN.match(line):
            download_count += 1
            continue
        # Skip empty carriage-return lines
        if line.strip() == '' and cleaned and cleaned[-1].strip() == '':
            continue
        cleaned.append(line)

    if download_count > 0:
        cleaned.append(f"  [Downloaded {download_count} dependencies]")

    return '\\n'.join(cleaned)


def main():
    event = json.load(sys.stdin)

    tool_name = event.get("tool_name", "")
    if tool_name != "Bash":
        print(json.dumps({"decision": "no_change"}))
        return

    tool_result = event.get("tool_result", {})
    stdout = tool_result.get("stdout", "")

    if not stdout:
        print(json.dumps({"decision": "no_change"}))
        return

    cleaned = clean_output(stdout)

    if len(cleaned) < len(stdout):
        result = {**tool_result, "stdout": cleaned}
        print(json.dumps({"decision": "replace", "tool_result": result}))
    else:
        print(json.dumps({"decision": "no_change"}))


if __name__ == "__main__":
    main()
"""

SETTINGS_WITH_HOOKS = {
    "hooks": {
        "PostToolUse": [
            {
                "matcher": "Bash",
                "hooks": [
                    {
                        "type": "command",
                        "command": "python3 .claude/hooks/strip_output.py",
                    }
                ],
            }
        ]
    }
}


def run_safe_hooks_benchmark(
    tasks: list[BaseTask],
    runner: ClaudeRunner,
    repeats: int,
    workdir,
) -> TechniqueResult:
    baseline = ConditionMetrics(label="no hooks (raw output)")
    optimized = ConditionMetrics(label="with ANSI/progress stripping hook")
    task_results = {}

    prompt = (
        "Run `python3 build.py` and tell me: did the build succeed? "
        "How many modules were compiled? Were there any warnings? "
        "Answer in one short paragraph."
    )

    def validate_build_response(response: str) -> bool:
        text = response.lower()
        has_success = "succeed" in text or "success" in text or "passed" in text
        has_count = "8" in text or "eight" in text
        has_warning = "warning" in text or "deprecated" in text
        return has_success and (has_count or has_warning)

    for rep in range(repeats):
        # --- Without hooks (baseline) ---
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "build.py").write_text(BUILD_SCRIPT)
            import stat
            (tmp / "build.py").chmod(stat.S_IRWXU)

            result = runner.run(prompt, cwd=tmp, model="sonnet")
            baseline.runs.append(result)

        # --- With hooks (optimized) ---
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "build.py").write_text(BUILD_SCRIPT)
            (tmp / "build.py").chmod(stat.S_IRWXU)

            # Set up hooks
            claude_dir = tmp / ".claude"
            claude_dir.mkdir()
            hooks_dir = claude_dir / "hooks"
            hooks_dir.mkdir()
            (hooks_dir / "strip_output.py").write_text(HOOK_SCRIPT)
            (claude_dir / "settings.local.json").write_text(
                json.dumps(SETTINGS_WITH_HOOKS, indent=2)
            )

            result = runner.run(prompt, cwd=tmp, model="sonnet")
            optimized.runs.append(result)

    task_results["build_analysis"] = {
        "baseline_passes": sum(
            1 for r in baseline.runs
            if r.success and validate_build_response(r.response_text)
        ),
        "optimized_passes": sum(
            1 for r in optimized.runs
            if r.success and validate_build_response(r.response_text)
        ),
        "total_runs": repeats,
    }

    return TechniqueResult(
        technique_name="Safe Hooks",
        baseline=baseline,
        optimized=optimized,
        task_results=task_results,
    )
