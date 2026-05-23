#!/usr/bin/env python3
"""
Token Reduction Benchmark — Main Entry Point

Runs benchmarks for safe token-reduction techniques and reports
empirical token savings + quality impact.

Usage:
    python run.py                    # Run all techniques, 3 repeats
    python run.py --techniques 1,2   # Run only techniques 1 and 2
    python run.py --repeats 5        # 5 repeats per condition
    python run.py --budget 10.0      # Max $10 total spend
    python run.py --dry-run          # Show what would run without executing
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

# Add benchmark dir to path
sys.path.insert(0, str(Path(__file__).parent))

from config import DEFAULT_REPEATS, MAX_TOTAL_BUDGET, TECHNIQUES
from runner import ClaudeRunner
from report import generate_report

# Import tasks
from tasks.bugfix_off_by_one import BugfixOffByOneTask
from tasks.implement_flatten import ImplementFlattenTask
from tasks.find_symbol import FindSymbolTask
from tasks.refactor_rename import RefactorRenameTask
from tasks.explain_code import ExplainCodeTask

# Import techniques
from techniques.t1_prompt_caching import run_prompt_caching_benchmark
from techniques.t2_claudemd_optimization import run_claudemd_optimization_benchmark
from techniques.t3_targeted_tools import run_targeted_tools_benchmark
from techniques.t3b_targeted_tools_multiturn import run_targeted_tools_multiturn_benchmark
from techniques.t4_safe_hooks import run_safe_hooks_benchmark
from techniques.t4b_safe_hooks_multiturn import run_safe_hooks_multiturn_benchmark
from techniques.t5_thinking_tokens import run_thinking_tokens_benchmark
from techniques.t6_model_selection import run_model_selection_benchmark


ALL_TASKS = [
    BugfixOffByOneTask(),
    ImplementFlattenTask(),
    FindSymbolTask(),
    RefactorRenameTask(),
    ExplainCodeTask(),
]

TECHNIQUE_RUNNERS = {
    "prompt_caching": ("T1: Prompt Caching", run_prompt_caching_benchmark),
    "claudemd_optimization": ("T2: CLAUDE.md Optimization", run_claudemd_optimization_benchmark),
    "targeted_tools": ("T3: Targeted Tool Usage (one-shot)", run_targeted_tools_benchmark),
    "targeted_tools_mt": ("T3b: Targeted Tool Usage (multi-turn)", run_targeted_tools_multiturn_benchmark),
    "safe_hooks": ("T4: Safe Hooks (one-shot)", run_safe_hooks_benchmark),
    "safe_hooks_mt": ("T4b: Safe Hooks (multi-turn)", run_safe_hooks_multiturn_benchmark),
    "thinking_tokens": ("T5: Thinking Token Management", run_thinking_tokens_benchmark),
    "model_selection": ("T6: Model Selection", run_model_selection_benchmark),
}


def get_cli_version() -> str:
    try:
        result = subprocess.run(
            ["claude", "--version"], capture_output=True, text=True, timeout=10
        )
        return result.stdout.strip().split("\n")[0] if result.returncode == 0 else "unknown"
    except Exception:
        return "unknown"


def check_cli_available() -> bool:
    try:
        result = subprocess.run(
            ["claude", "--version"], capture_output=True, text=True, timeout=10
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def parse_args():
    parser = argparse.ArgumentParser(
        description="Token Reduction Benchmark for Claude Code"
    )
    parser.add_argument(
        "--techniques",
        type=str,
        default="all",
        help="Comma-separated technique numbers (1-8) or 'all'. "
             "1=caching, 2=claudemd, 3=targeted(1-shot), 3b=targeted(multi-turn), "
             "4=hooks(1-shot), 4b=hooks(multi-turn), 5=thinking, 6=models",
    )
    parser.add_argument(
        "--repeats",
        type=int,
        default=DEFAULT_REPEATS,
        help=f"Number of repeats per condition (default: {DEFAULT_REPEATS})",
    )
    parser.add_argument(
        "--budget",
        type=float,
        default=MAX_TOTAL_BUDGET,
        help=f"Maximum total spend in USD (default: ${MAX_TOTAL_BUDGET})",
    )
    parser.add_argument(
        "--tasks",
        type=str,
        default="all",
        help="Comma-separated task names or 'all'",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be run without executing",
    )
    return parser.parse_args()


def select_techniques(spec: str) -> list[str]:
    if spec == "all":
        return list(TECHNIQUE_RUNNERS.keys())

    # Map shorthand numbers to keys
    num_to_key = {
        "1": "prompt_caching",
        "2": "claudemd_optimization",
        "3": "targeted_tools",
        "3b": "targeted_tools_mt",
        "4": "safe_hooks",
        "4b": "safe_hooks_mt",
        "5": "thinking_tokens",
        "6": "model_selection",
    }

    parts = [x.strip().lower() for x in spec.split(",")]
    selected = []
    for p in parts:
        if p in num_to_key:
            selected.append(num_to_key[p])
        elif p in TECHNIQUE_RUNNERS:
            selected.append(p)
        else:
            print(f"Warning: technique '{p}' not found (valid: 1-6, 3b, 4b, or key names)")
    return selected


def select_tasks(spec: str) -> list:
    if spec == "all":
        return ALL_TASKS
    names = [x.strip() for x in spec.split(",")]
    return [t for t in ALL_TASKS if t.name in names]


def main():
    args = parse_args()

    # Pre-flight checks
    if not check_cli_available():
        print("ERROR: 'claude' CLI not found. Install Claude Code first.")
        print("  https://docs.anthropic.com/en/docs/claude-code")
        sys.exit(1)

    cli_version = get_cli_version()
    print(f"Claude Code: {cli_version}")
    print(f"Budget: ${args.budget:.2f} max")
    print(f"Repeats: {args.repeats} per condition")
    print()

    # Select what to run
    techniques = select_techniques(args.techniques)
    tasks = select_tasks(args.tasks)

    if not techniques:
        print("ERROR: No valid techniques selected.")
        sys.exit(1)

    print(f"Techniques: {len(techniques)}")
    for t in techniques:
        label, _ = TECHNIQUE_RUNNERS[t]
        print(f"  - {label}")

    print(f"\nTasks: {len(tasks)}")
    for t in tasks:
        print(f"  - {t.name}: {t.description}")

    # Estimate calls
    # Rough estimate: 2 conditions × repeats × tasks per technique
    est_calls = len(techniques) * 2 * args.repeats * max(len(tasks), 1)
    print(f"\nEstimated CLI calls: ~{est_calls}")
    print(f"Estimated time: ~{est_calls * 8 // 60} minutes")
    print()

    if args.dry_run:
        print("[DRY RUN] Would execute the above. Exiting.")
        sys.exit(0)

    # Run benchmarks
    runner = ClaudeRunner(total_budget=args.budget)
    results = []
    workdir = Path(__file__).parent

    for technique_key in techniques:
        label, run_fn = TECHNIQUE_RUNNERS[technique_key]
        print(f"\n{'='*60}")
        print(f"  Running: {label}")
        print(f"{'='*60}")

        start = time.time()
        try:
            result = run_fn(tasks, runner, args.repeats, workdir)
            elapsed = time.time() - start
            results.append(result)

            print(f"  Done in {elapsed:.1f}s | "
                  f"Savings: {result.token_savings_pct:+.1f}% | "
                  f"Quality: {'MAINTAINED' if result.quality_maintained else 'DEGRADED'}")
            print(f"  Budget used: ${runner.total_spent:.4f} / ${args.budget:.2f}")

        except KeyboardInterrupt:
            print("\n  Interrupted! Generating partial report...")
            break
        except Exception as e:
            print(f"  ERROR: {e}")
            continue

        if runner.total_spent >= args.budget:
            print(f"\n  Budget limit reached (${runner.total_spent:.2f}). Stopping.")
            break

    # Generate report
    if results:
        report = generate_report(results, cli_version)
        print(report)
    else:
        print("\nNo results to report.")


if __name__ == "__main__":
    main()
