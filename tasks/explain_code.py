"""Task: Explain what a function does."""

from pathlib import Path

from tasks import BaseTask


class ExplainCodeTask(BaseTask):
    @property
    def name(self) -> str:
        return "explain_code"

    @property
    def description(self) -> str:
        return "Explain what the search_rotated function does"

    def setup(self, workdir: Path) -> None:
        code = '''\
def search_rotated(nums, target):
    left, right = 0, len(nums) - 1

    while left <= right:
        mid = (left + right) // 2

        if nums[mid] == target:
            return mid

        if nums[left] <= nums[mid]:
            if nums[left] <= target < nums[mid]:
                right = mid - 1
            else:
                left = mid + 1
        else:
            if nums[mid] < target <= nums[right]:
                left = mid + 1
            else:
                right = mid - 1

    return -1
'''
        (workdir / "search.py").write_text(code)

    def get_prompt(self) -> str:
        return (
            "Read search.py and explain what the search_rotated function does "
            "in ONE sentence. Be specific about the algorithm and input type."
        )

    def validate(self, response: str, workdir: Path) -> bool:
        text = response.lower()
        # Must mention: sorted/rotated array + search/find + binary search concept
        has_rotated = "rotat" in text
        has_sorted = "sort" in text
        has_search = "search" in text or "find" in text or "look" in text
        has_array = "array" in text or "list" in text

        # Need at least 3 of the 4 key concepts
        score = sum([has_rotated, has_sorted, has_search, has_array])
        return score >= 3
