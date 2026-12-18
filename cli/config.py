"""Explicit operator configuration. Never load a target repository's .env implicitly."""

import os
from pathlib import Path

import click
from dotenv import dotenv_values

from core.reasoning.compliance_llm import ComplianceLLM, anthropic_generator


def reasoning(live: bool | None, env_file: Path | None) -> ComplianceLLM:
    values = dotenv_values(env_file, interpolate=False) if env_file else {}

    def get(name: str) -> str:
        return (os.getenv(name) or values.get(name) or "").strip()

    if live is None:
        live = get("MOCK_LLM").lower() in {"false", "off", "0", "no"}
    if not live:
        return ComplianceLLM()
    key, model = get("ANTHROPIC_API_KEY"), get("LLM_MODEL")
    if not key or not model:
        raise click.UsageError("Live mode requires ANTHROPIC_API_KEY and LLM_MODEL.")
    try:
        return ComplianceLLM(anthropic_generator(key, model))
    except ImportError as exc:
        raise click.UsageError("Install legallens[live] to enable live mode.") from exc
