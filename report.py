"""Report generation: terminal table and JSON output."""

import json
from datetime import datetime
from pathlib import Path

from config import RESULTS_DIR
from metrics import TechniqueResult


def generate_report(results: list[TechniqueResult], cli_version: str) -> str:
    """Generate a formatted terminal report and save JSON."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Save raw JSON
    RESULTS_DIR.mkdir(exist_ok=True)
    json_path = RESULTS_DIR / f"run_{timestamp}.json"
    json_data = {
        "timestamp": timestamp,
        "cli_version": cli_version,
        "results": [r.to_dict() for r in results],
    }
    json_path.write_text(json.dumps(json_data, indent=2))

    # Build terminal table
    lines = []
    lines.append("")
    lines.append("=" * 90)
    lines.append("  TOKEN REDUCTION BENCHMARK RESULTS")
    lines.append(f"  {datetime.now().strftime('%Y-%m-%d %H:%M')}  |  Claude Code {cli_version}")
    lines.append("=" * 90)
    lines.append("")

    # Header
    header = f"{'Technique':<26} {'Baseline':<14} {'Optimized':<14} {'Savings':<10} {'Quality':<12} {'Verdict'}"
    lines.append(header)
    lines.append("-" * 90)

    for r in results:
        baseline_str = f"${r.baseline.avg_cost:.4f}"
        optimized_str = f"${r.optimized.avg_cost:.4f}"
        savings_str = f"{r.cost_savings_pct:+.1f}%"

        b_pass = sum(1 for run in r.baseline.runs if run.success)
        o_pass = sum(1 for run in r.optimized.runs if run.success)
        quality_str = f"{o_pass}/{len(r.optimized.runs)} pass"

        verdict = "SAFE" if r.quality_maintained else "RISKY"

        lines.append(
            f"{r.technique_name:<26} {baseline_str:<14} {optimized_str:<14} "
            f"{savings_str:<10} {quality_str:<12} {verdict}"
        )

    lines.append("-" * 90)
    lines.append("")

    # Cost summary
    total_baseline_cost = sum(r.baseline.avg_cost for r in results)
    total_optimized_cost = sum(r.optimized.avg_cost for r in results)
    if total_baseline_cost > 0:
        total_savings = (
            (total_baseline_cost - total_optimized_cost) / total_baseline_cost * 100
        )
        lines.append(f"  Total cost:  baseline ${total_baseline_cost:.4f}  |  "
                     f"optimized ${total_optimized_cost:.4f}  |  "
                     f"savings {total_savings:.1f}%")
    lines.append("")

    # Per-technique details
    lines.append("  DETAIL BREAKDOWN:")
    lines.append("")
    for r in results:
        lines.append(f"  [{r.technique_name}]")
        lines.append(f"    Baseline:  {r.baseline.avg_effective_input_tokens:.0f} effective input tok, "
                     f"{r.baseline.avg_output_tokens:.0f} output tok, "
                     f"${r.baseline.avg_cost:.4f}/call")
        lines.append(f"    Optimized: {r.optimized.avg_effective_input_tokens:.0f} effective input tok, "
                     f"{r.optimized.avg_output_tokens:.0f} output tok, "
                     f"${r.optimized.avg_cost:.4f}/call")
        lines.append(f"    Token savings: {r.token_savings_pct:+.1f}% | "
                     f"Cost savings: {r.cost_savings_pct:+.1f}%")

        if r.baseline.avg_cache_read > 0 or r.optimized.avg_cache_read > 0:
            lines.append(f"    Cache:     baseline read={r.baseline.avg_cache_read:.0f}, "
                         f"optimized read={r.optimized.avg_cache_read:.0f}")

        for task_name, task_data in r.task_results.items():
            bp = task_data.get("baseline_passes", 0)
            op = task_data.get("optimized_passes", 0)
            tr = task_data.get("total_runs", 0) or task_data.get("baseline_runs", 0)
            lines.append(f"    Task '{task_name}': baseline {bp}/{tr}, optimized {op}/{tr}")
        lines.append("")

    lines.append(f"  Full results: {json_path}")
    lines.append("=" * 90)
    lines.append("")

    report = "\n".join(lines)
    # Also save report as text
    report_path = RESULTS_DIR / f"report_{timestamp}.txt"
    report_path.write_text(report)

    return report


def _format_tokens(tokens: float) -> str:
    if tokens >= 1_000_000:
        return f"{tokens / 1_000_000:.1f}M tok"
    elif tokens >= 1_000:
        return f"{tokens / 1_000:.1f}K tok"
    else:
        return f"{tokens:.0f} tok"
