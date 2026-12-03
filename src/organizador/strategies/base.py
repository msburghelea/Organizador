"""Common interface for every organizing strategy."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from ..core.models import FileInfo, Plan
from ..core.planner import Assignment, build_plan


class Strategy(ABC):
    """A strategy decides *where* each file should go. It never moves anything."""

    name: str = "base"

    @abstractmethod
    def assign(self, files: list[FileInfo]) -> list[Assignment]:
        ...

    def plan(self, root: Path, files: list[FileInfo]) -> Plan:
        return build_plan(root, self.assign(files), self.name)
