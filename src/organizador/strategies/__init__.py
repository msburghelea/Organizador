"""Strategies decide where each file goes. They never touch the disk."""

from .base import Strategy
from .by_extension import ExtensionStrategy

__all__ = ["Strategy", "ExtensionStrategy"]
