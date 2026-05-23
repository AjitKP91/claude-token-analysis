"""Technique 3: Targeted Tool Usage benchmark.

Compares behavior with/without instructions to use targeted reads (offset/limit, grep).
Measures total input tokens consumed by tool results.
"""

import tempfile
from pathlib import Path

from metrics import ConditionMetrics, TechniqueResult
from runner import ClaudeRunner
from tasks import BaseTask

# Large file that benefits from targeted reads
LARGE_FILE_CONTENT = """\
# Configuration Module
# This file contains various utility functions for the application.

import os
import sys
import json
import logging
from typing import Optional, Dict, List, Any
from pathlib import Path


logger = logging.getLogger(__name__)


def load_config(path: str) -> Dict[str, Any]:
    \"\"\"Load configuration from a JSON file.\"\"\"
    with open(path) as f:
        return json.load(f)


def save_config(path: str, data: Dict[str, Any]) -> None:
    \"\"\"Save configuration to a JSON file.\"\"\"
    with open(path, 'w') as f:
        json.dump(data, f, indent=2)


def get_env_var(name: str, default: Optional[str] = None) -> str:
    \"\"\"Get environment variable with optional default.\"\"\"
    value = os.environ.get(name, default)
    if value is None:
        raise ValueError(f"Environment variable {name} is not set")
    return value


def setup_logging(level: str = "INFO", log_file: Optional[str] = None) -> None:
    \"\"\"Configure application logging.\"\"\"
    handlers = [logging.StreamHandler()]
    if log_file:
        handlers.append(logging.FileHandler(log_file))
    logging.basicConfig(level=getattr(logging, level), handlers=handlers)


def parse_connection_string(conn_str: str) -> Dict[str, str]:
    \"\"\"Parse a database connection string into components.\"\"\"
    parts = {}
    for item in conn_str.split(';'):
        if '=' in item:
            key, value = item.split('=', 1)
            parts[key.strip()] = value.strip()
    return parts


def validate_email(email: str) -> bool:
    \"\"\"Validate an email address format.\"\"\"
    import re
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))


def format_bytes(num_bytes: int) -> str:
    \"\"\"Format byte count into human-readable string.\"\"\"
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if abs(num_bytes) < 1024.0:
            return f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.1f} PB"


def retry_operation(func, max_retries: int = 3, delay: float = 1.0):
    \"\"\"Retry a function call with exponential backoff.\"\"\"
    import time
    for attempt in range(max_retries):
        try:
            return func()
        except Exception as e:
            if attempt == max_retries - 1:
                raise
            time.sleep(delay * (2 ** attempt))
            logger.warning(f"Retry {attempt + 1}/{max_retries}: {e}")


def merge_dicts(base: Dict, override: Dict) -> Dict:
    \"\"\"Deep merge two dictionaries.\"\"\"
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_dicts(result[key], value)
        else:
            result[key] = value
    return result


def truncate_string(s: str, max_length: int = 100, suffix: str = "...") -> str:
    \"\"\"Truncate string to max_length, adding suffix if truncated.\"\"\"
    if len(s) <= max_length:
        return s
    return s[:max_length - len(suffix)] + suffix


def chunk_list(lst: List, chunk_size: int) -> List[List]:
    \"\"\"Split a list into chunks of specified size.\"\"\"
    return [lst[i:i + chunk_size] for i in range(0, len(lst), chunk_size)]


def flatten_dict(d: Dict, parent_key: str = '', sep: str = '.') -> Dict:
    \"\"\"Flatten a nested dictionary with dot notation keys.\"\"\"
    items = []
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(flatten_dict(v, new_key, sep=sep).items())
        else:
            items.append((new_key, v))
    return dict(items)


# BUG: This function has an off-by-one error in pagination
def paginate_results(items: List, page: int, per_page: int = 20) -> Dict:
    \"\"\"Paginate a list of items.\"\"\"
    total = len(items)
    total_pages = (total + per_page - 1) // per_page
    start = page * per_page  # BUG: should be (page - 1) * per_page for 1-indexed
    end = start + per_page
    return {
        'items': items[start:end],
        'page': page,
        'per_page': per_page,
        'total': total,
        'total_pages': total_pages,
    }


def sanitize_filename(filename: str) -> str:
    \"\"\"Remove or replace characters that are invalid in filenames.\"\"\"
    import re
    sanitized = re.sub(r'[<>:"/\\\\|?*]', '_', filename)
    sanitized = sanitized.strip('. ')
    return sanitized or 'unnamed'


def compute_hash(data: str, algorithm: str = 'sha256') -> str:
    \"\"\"Compute hash of a string.\"\"\"
    import hashlib
    h = hashlib.new(algorithm)
    h.update(data.encode())
    return h.hexdigest()


def timeit(func):
    \"\"\"Decorator to measure function execution time.\"\"\"
    import time
    import functools
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = func(*args, **kwargs)
        elapsed = time.perf_counter() - start
        logger.debug(f"{func.__name__} took {elapsed:.3f}s")
        return result
    return wrapper
"""

TARGETED_INSTRUCTION = """\
# Project

When reading files: grep for the relevant function/symbol first, then read only the specific lines needed using offset/limit. Never read entire large files when you only need a small section.
"""

NO_INSTRUCTION = """\
# Project

Python utility module.
"""


def run_targeted_tools_benchmark(
    tasks: list[BaseTask],
    runner: ClaudeRunner,
    repeats: int,
    workdir,
) -> TechniqueResult:
    baseline = ConditionMetrics(label="no targeting instruction")
    optimized = ConditionMetrics(label="with targeting instruction")
    task_results = {}

    # Use a custom task that benefits from targeted reads
    custom_prompt = (
        "Find and fix the pagination bug in config_utils.py. "
        "The paginate_results function has an off-by-one error for 1-indexed pages. "
        "Print ONLY the corrected function."
    )

    def validate_pagination_fix(response: str, workdir: Path) -> bool:
        text = response.lower().replace(" ", "")
        return "(page-1)" in text or "page-1" in text or "(page - 1)" in text.replace(" ", "")

    for rep in range(repeats):
        # --- Without targeting instruction (baseline) ---
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "config_utils.py").write_text(LARGE_FILE_CONTENT)
            claude_dir = tmp / ".claude"
            claude_dir.mkdir()
            (claude_dir / "CLAUDE.md").write_text(NO_INSTRUCTION)

            result = runner.run(custom_prompt, cwd=tmp, model="sonnet")
            baseline.runs.append(result)

        # --- With targeting instruction (optimized) ---
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "config_utils.py").write_text(LARGE_FILE_CONTENT)
            claude_dir = tmp / ".claude"
            claude_dir.mkdir()
            (claude_dir / "CLAUDE.md").write_text(TARGETED_INSTRUCTION)

            result = runner.run(custom_prompt, cwd=tmp, model="sonnet")
            optimized.runs.append(result)

    task_results["pagination_fix"] = {
        "baseline_passes": sum(
            1 for r in baseline.runs
            if r.success and validate_pagination_fix(r.response_text, Path("."))
        ),
        "optimized_passes": sum(
            1 for r in optimized.runs
            if r.success and validate_pagination_fix(r.response_text, Path("."))
        ),
        "total_runs": repeats,
    }

    return TechniqueResult(
        technique_name="Targeted Tool Usage",
        baseline=baseline,
        optimized=optimized,
        task_results=task_results,
    )
