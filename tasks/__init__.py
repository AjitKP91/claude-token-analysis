"""Base class for benchmark tasks."""

from abc import ABC, abstractmethod
from pathlib import Path


class BaseTask(ABC):
    """A benchmark task with setup, prompt, and validation."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Short identifier for this task."""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """One-line description."""
        ...

    @abstractmethod
    def setup(self, workdir: Path) -> None:
        """Write fixture files into workdir."""
        ...

    @abstractmethod
    def get_prompt(self) -> str:
        """Return the prompt to send to Claude."""
        ...

    @abstractmethod
    def validate(self, response: str, workdir: Path) -> bool:
        """Return True if the response is correct."""
        ...
