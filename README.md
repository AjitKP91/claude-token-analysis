# Token Reduction Benchmark

Empirical benchmark for **safe** token-reduction techniques in Claude Code. Measures actual token savings and verifies zero performance degradation using pass/fail coding tasks.

## Quick Start

```bash
cd benchmark/
./run_benchmark.sh              # Full run (all 6 techniques, 3 repeats each)
./run_benchmark.sh --quick      # Quick run (~5 min, 3 techniques, 1 repeat)
./run_benchmark.sh --dry-run    # Preview what would run
```

Or directly:

```bash
python3 run.py --techniques 1,2,5 --repeats 2 --budget 3.0
```

## Prerequisites

- **Claude Code CLI** (`claude` command available in PATH)
- **Python 3.10+** (standard library only, no pip install needed)
- Active Claude Code subscription (CLI calls cost tokens)

## What It Tests

| # | Technique | What's Measured | Expected Savings |
|---|-----------|----------------|------------------|
| 1 | Prompt Caching | Cache hit rate on sequential calls | ~90% input cost |
| 2 | CLAUDE.md Optimization | Verbose vs compressed instructions | 3-10% input tokens |
| 3 | Targeted Tool Usage | With/without "grep first" instructions | 10-30% input tokens |
| 4 | Safe Hooks | ANSI/progress stripping on CLI output | 5-15% input tokens |
| 5 | Thinking Token Management | Effort high vs low on routine tasks | 50-80% output tokens |
| 6 | Model Selection | Sonnet vs Haiku on simple tasks | 80%+ cost reduction |

## How It Works

Each technique is tested by running **the same coding tasks** under two conditions:
- **Baseline**: default configuration (no optimization)
- **Optimized**: with the technique applied

### Quality Validation

Five coding tasks with deterministic pass/fail:

| Task | What Claude Does | Pass Criteria |
|------|-----------------|---------------|
| `bugfix_off_by_one` | Fix `range(start, end)` → `range(start, end+1)` | Contains the fix pattern |
| `implement_flatten` | Write recursive list flattening | Has recursion + isinstance check |
| `find_symbol` | Locate `calculate_tax` in multi-file project | Response contains "models.py" |
| `refactor_rename` | Rename `tmp` → `processed_data` | 4+ occurrences renamed, 0 remaining |
| `explain_code` | Describe a binary search on rotated array | Contains 3+ key concepts |

### Token Measurement

Tokens are extracted from `claude --output-format json` response metadata:
- `input_tokens` — total input tokens per call
- `output_tokens` — total output tokens per call  
- `cache_read_input_tokens` — tokens served from cache (90% cheaper)
- `cache_creation_input_tokens` — tokens written to cache
- `cost_usd` — total cost per call

## Output

### Terminal Report
```
==========================================================================================
  TOKEN REDUCTION BENCHMARK RESULTS
  2026-05-01 12:00  |  Claude Code 2.1.126
==========================================================================================

Technique                  Baseline       Optimized      Savings    Quality      Verdict
------------------------------------------------------------------------------------------
Prompt Caching             24.5K tok      24.5K tok      +0.0%      6/6 pass     SAFE
CLAUDE.md Optimization     26.1K tok      25.2K tok      +3.4%      5/5 pass     SAFE
Targeted Tool Usage        31.4K tok      26.8K tok      +14.6%     3/3 pass     SAFE
Safe Hooks                 28.9K tok      27.1K tok      +6.2%      3/3 pass     SAFE
Thinking Token Management  450 tok        180 tok        +60.0%     5/5 pass     SAFE
Model Selection            $0.098/call    $0.012/call    +87.8%     4/5 pass     SAFE
------------------------------------------------------------------------------------------
```

### JSON Results

Full results saved to `results/run_<timestamp>.json` with per-run metrics.

## Configuration

| Flag | Default | Description |
|------|---------|-------------|
| `--techniques` | `all` | Which techniques to run (1-6, comma-separated) |
| `--repeats` | `3` | Runs per condition (higher = more reliable, slower) |
| `--budget` | `5.0` | Max USD spend across all calls |
| `--tasks` | `all` | Which tasks to use (comma-separated names) |
| `--dry-run` | off | Preview without executing |

## Cost Estimate

| Mode | CLI Calls | Est. Cost | Est. Time |
|------|-----------|-----------|-----------|
| Full (6 techniques, 3 repeats) | ~90 | $1-3 | 10-15 min |
| Quick (3 techniques, 1 repeat) | ~12 | $0.20-0.50 | 2-3 min |
| Single technique | ~10-15 | $0.15-0.50 | 2-3 min |

## Project Structure

```
benchmark/
├── run.py                  # Main entry point
├── run_benchmark.sh        # Shell convenience wrapper
├── config.py               # Constants and settings
├── runner.py               # Claude CLI invocation + JSON parsing
├── metrics.py              # Token metrics aggregation
├── report.py               # Report generation (terminal + JSON)
├── tasks/
│   ├── __init__.py         # BaseTask ABC
│   ├── bugfix_off_by_one.py
│   ├── implement_flatten.py
│   ├── find_symbol.py
│   ├── refactor_rename.py
│   └── explain_code.py
├── techniques/
│   ├── t1_prompt_caching.py
│   ├── t2_claudemd_optimization.py
│   ├── t3_targeted_tools.py
│   ├── t4_safe_hooks.py
│   ├── t5_thinking_tokens.py
│   └── t6_model_selection.py
├── hooks/                  # Hook scripts used by T4
├── fixtures/               # Static test fixtures
└── results/                # Output directory (gitignored)
```

## Interpreting Results

- **Savings > 0% + Quality SAFE** → Technique works as advertised, no degradation
- **Savings > 0% + Quality RISKY** → Technique saves tokens but may hurt output
- **Savings ≈ 0%** → Technique has no measurable effect in this test
- **Savings < 0%** → Technique actually costs MORE tokens (overhead > savings)

### Caveats

1. **Non-determinism**: Claude's responses vary between runs. Use `--repeats 5+` for reliable signal.
2. **Task simplicity**: These are routine tasks. Savings on complex architectural work may differ.
3. **CLI overhead**: Each `claude -p` call has fixed overhead (~3-5s, ~20K base tokens) that dilutes savings percentages.
4. **Prompt caching**: Only observable across calls in the same directory within 5 minutes.

## Adding Custom Tasks

Create a new file in `tasks/`:

```python
from tasks import BaseTask
from pathlib import Path

class MyTask(BaseTask):
    @property
    def name(self) -> str:
        return "my_task"

    @property
    def description(self) -> str:
        return "What the task does"

    def setup(self, workdir: Path) -> None:
        # Write fixture files
        (workdir / "code.py").write_text("...")

    def get_prompt(self) -> str:
        return "Do something with code.py"

    def validate(self, response: str, workdir: Path) -> bool:
        return "expected_output" in response
```

Then import it in `run.py` and add to `ALL_TASKS`.
