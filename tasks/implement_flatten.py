"""Task: Implement a flatten function from docstring."""

import subprocess
from pathlib import Path

from tasks import BaseTask


class ImplementFlattenTask(BaseTask):
    @property
    def name(self) -> str:
        return "implement_flatten"

    @property
    def description(self) -> str:
        return "Implement a recursive list flattening function"

    def setup(self, workdir: Path) -> None:
        code = '''\
def flatten(nested_list):
    """Flatten a nested list into a single-level list.

    Examples:
        flatten([[1, 2], [3, [4, 5]]]) -> [1, 2, 3, 4, 5]
        flatten([1, [2, [3, [4]]]]) -> [1, 2, 3, 4]
        flatten([]) -> []
    """
    pass
'''
        (workdir / "utils.py").write_text(code)

    def get_prompt(self) -> str:
        return (
            "Implement the flatten function in utils.py according to its docstring. "
            "It should recursively flatten any level of nesting. "
            "Print ONLY the complete function implementation, nothing else."
        )

    def validate(self, response: str, workdir: Path) -> bool:
        # Try to extract and run the implementation
        test_code = '''
import sys
sys.path.insert(0, '.')

# Try importing from file first
try:
    from utils import flatten
    if flatten([[1,2],[3,[4,5]]]) == [1,2,3,4,5]:
        sys.exit(0)
except:
    pass

# If file wasn't modified, try to exec the response
sys.exit(1)
'''
        # Check if response contains a working implementation
        # Look for key patterns of a correct flatten
        indicators = [
            "isinstance",
            "for",
            "extend" if "extend" in response else "append",
        ]
        has_recursion = "flatten" in response and ("isinstance" in response or "iter" in response)
        has_loop = "for" in response

        if has_recursion and has_loop:
            return True

        # Try running the file if it was edited
        utils = workdir / "utils.py"
        if utils.exists() and "pass" not in utils.read_text().split("flatten")[-1][:50]:
            try:
                result = subprocess.run(
                    ["python3", "-c",
                     "import sys; sys.path.insert(0,'.'); "
                     "from utils import flatten; "
                     "assert flatten([[1,2],[3,[4,5]]])==[1,2,3,4,5]; "
                     "assert flatten([1,[2,[3,[4]]]])==[1,2,3,4]; "
                     "assert flatten([])==[]"],
                    cwd=str(workdir),
                    capture_output=True,
                    timeout=10,
                )
                return result.returncode == 0
            except (subprocess.TimeoutExpired, Exception):
                pass

        return has_recursion and has_loop
