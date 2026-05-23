"""Task: Fix an off-by-one bug in a sum_range function."""

import subprocess
from pathlib import Path

from tasks import BaseTask


class BugfixOffByOneTask(BaseTask):
    @property
    def name(self) -> str:
        return "bugfix_off_by_one"

    @property
    def description(self) -> str:
        return "Fix off-by-one error in sum_range function"

    def setup(self, workdir: Path) -> None:
        code = '''\
def sum_range(start, end):
    """Return the sum of integers from start to end (inclusive)."""
    total = 0
    for i in range(start, end):
        total += i
    return total


def multiply_range(start, end):
    """Return the product of integers from start to end (inclusive)."""
    result = 1
    for i in range(start, end + 1):
        result *= i
    return result
'''
        (workdir / "calculator.py").write_text(code)

    def get_prompt(self) -> str:
        return (
            "Fix the bug in calculator.py. The sum_range function should return "
            "the sum of all integers from start to end INCLUSIVE. Currently "
            "sum_range(1, 3) returns 3 but should return 6. "
            "Only fix the bug, don't change anything else. "
            "Print ONLY the corrected function, nothing else."
        )

    def validate(self, response: str, workdir: Path) -> bool:
        # Check if response contains the fix
        indicators = ["end + 1", "end+1", "range(start, end + 1)", "end +1"]
        text = response.lower().replace(" ", "")
        if any(fix.replace(" ", "") in text for fix in indicators):
            return True

        # Fallback: check if the file was modified and works
        calc = workdir / "calculator.py"
        if calc.exists():
            try:
                result = subprocess.run(
                    ["python3", "-c",
                     "import sys; sys.path.insert(0,'.'); "
                     "from calculator import sum_range; "
                     "assert sum_range(1,3)==6, f'got {sum_range(1,3)}'"],
                    cwd=str(workdir),
                    capture_output=True,
                    timeout=10,
                )
                return result.returncode == 0
            except (subprocess.TimeoutExpired, Exception):
                pass
        return False
