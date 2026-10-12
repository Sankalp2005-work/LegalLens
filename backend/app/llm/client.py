"""Small provider wrapper for the Anthropic Messages API."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

DOTENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(DOTENV_PATH, override=False)


def mock_llm_enabled() -> bool:
    """Return whether the local canned response mode is enabled."""
    # Keep local runs free of external API calls unless a developer opts in.
    return os.getenv("MOCK_LLM", "true").strip().lower() in {"1", "true", "yes", "on"}


class LLMClient:
    """Keep provider configuration and SDK details out of API handlers."""

    def __init__(self) -> None:
        self.api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        self.model = os.getenv("LLM_MODEL", "claude-sonnet-5-5").strip()

    def generate(self, system: str, user: str, max_tokens: int) -> str:
        """Generate one response, with a 20-second timeout and one retry."""
        if not self.api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not configured")

        # Import only when a real API call is requested; mock mode needs no SDK.
        from anthropic import Anthropic

        client = Anthropic(api_key=self.api_key, timeout=20.0, max_retries=1)
        response = client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(block.text for block in response.content if getattr(block, "type", None) == "text")
