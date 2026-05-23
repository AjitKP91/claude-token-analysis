"""Task: Rename a variable across a file."""

from pathlib import Path

from tasks import BaseTask


class RefactorRenameTask(BaseTask):
    @property
    def name(self) -> str:
        return "refactor_rename"

    @property
    def description(self) -> str:
        return "Rename variable 'tmp' to 'processed_data' throughout file"

    def setup(self, workdir: Path) -> None:
        code = '''\
def process_records(records):
    """Process a list of raw records into structured data."""
    tmp = []
    for record in records:
        if record.get("active"):
            tmp.append({
                "id": record["id"],
                "name": record["name"].strip(),
                "score": record.get("score", 0),
            })

    tmp.sort(key=lambda x: x["score"], reverse=True)

    # Add rank based on position
    for i, item in enumerate(tmp):
        item["rank"] = i + 1

    return tmp


def filter_top_records(records, n=10):
    """Get top N records by score."""
    tmp = process_records(records)
    return tmp[:n]
'''
        (workdir / "data_processor.py").write_text(code)

    def get_prompt(self) -> str:
        return (
            "In data_processor.py, rename ALL occurrences of the variable 'tmp' "
            "to 'processed_data'. Print the complete modified file content."
        )

    def validate(self, response: str, workdir: Path) -> bool:
        # Check that response has processed_data and no tmp variable usage
        text = response

        # Must contain processed_data
        has_new_name = text.count("processed_data") >= 4

        # Should not contain tmp as a variable (but allow it in strings/comments)
        lines = [l for l in text.split("\n")
                 if "tmp" in l and not l.strip().startswith("#") and '"tmp"' not in l]
        no_old_name = len(lines) == 0

        return has_new_name and no_old_name
