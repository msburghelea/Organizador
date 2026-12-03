"""What the app needs from an AI provider: send a prompt, get JSON back.

Keeping this tiny means Gemini can be swapped for another provider (OpenAI,
a local model with Ollama...) by writing a single class.
"""

from __future__ import annotations

from typing import Any, Protocol


class AIError(Exception):
    """An error with a message that can be shown to the user as is."""


class AIProvider(Protocol):
    name: str
    model: str

    def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        """Return the model's answer, parsed, following ``schema``. Raises AIError."""
        ...

    def check(self) -> None:
        """Make a tiny request to confirm the key and model work. Raises AIError."""
        ...
