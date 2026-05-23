"""Configuration constants for the token-reduction benchmark."""

from pathlib import Path

# Paths
BENCHMARK_DIR = Path(__file__).parent
FIXTURES_DIR = BENCHMARK_DIR / "fixtures"
RESULTS_DIR = BENCHMARK_DIR / "results"
HOOKS_DIR = BENCHMARK_DIR / "hooks"

# Claude CLI settings
DEFAULT_MODEL = "sonnet"
AVAILABLE_MODELS = ["sonnet", "haiku", "opus"]
EFFORT_LEVELS = ["low", "medium", "high"]
MAX_BUDGET_PER_CALL = 0.50  # USD
MAX_TOTAL_BUDGET = 5.0  # USD

# Benchmark settings
DEFAULT_REPEATS = 3
CACHE_TTL_SECONDS = 300  # 5 minutes
INTER_CALL_DELAY = 5  # seconds between sequential caching calls

# Technique IDs
TECHNIQUES = [
    "prompt_caching",
    "claudemd_optimization",
    "targeted_tools",
    "safe_hooks",
    "thinking_tokens",
    "model_selection",
]
