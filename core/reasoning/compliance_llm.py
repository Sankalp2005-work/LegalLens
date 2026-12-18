"""Two structured decisions with deterministic, no-key defaults."""

import json
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel, ConfigDict, Field

from core.findings import Candidate
from core.knowledge_base.corpus import Passage

from . import prompts


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    evidence_id: str
    passage_id: str


class Proposal(Selection):
    review: bool
    reason: str = Field(min_length=1, max_length=1500)


class Verdict(Selection):
    accept: bool


class ReasoningError(RuntimeError):
    """No provider payload or prompt should leak into logs."""


Response = TypeVar("Response", bound=Selection)
Generate = Callable[[str, str], str]


def anthropic_generator(key: str, model: str) -> Generate:
    from anthropic import Anthropic

    client = Anthropic(api_key=key, timeout=20.0, max_retries=1)

    def generate(system: str, user: str) -> str:
        response = client.messages.create(
            model=model, max_tokens=800, system=system, messages=[{"role": "user", "content": user}]
        )
        return "".join(block.text for block in response.content if block.type == "text")

    return generate


def _evidence(candidate: Candidate) -> dict:
    return {
        "evidence_id": candidate.key,
        "rule": candidate.rule,
        "line": candidate.line,
        "source_line": candidate.source_line,
        "observation": candidate.observation,
        "review_action": candidate.action,
    }


def _excerpt(passage: Passage) -> dict:
    return {
        "passage_id": passage.id,
        "authority": passage.authority,
        "section": passage.section,
        "version": passage.version,
        "quote": passage.quote,
        "notes": passage.context,
    }


class ComplianceLLM:
    def __init__(self, generate: Generate | None = None):
        self.generate = generate
        self.mode = "live" if generate else "local"

    def _request(self, prompt: str, data: dict, schema: type[Response]) -> Response:
        if self.generate is None:
            raise ReasoningError("No provider configured")
        try:
            return schema.model_validate_json(self.generate(prompt, json.dumps(data)))
        except Exception:
            raise ReasoningError("Model request or structured response failed") from None

    def propose(self, candidate: Candidate, passages: list[Passage]) -> Proposal:
        if not self.generate:
            return Proposal(
                evidence_id=candidate.key,
                passage_id=passages[0].id,
                review=True,
                reason=candidate.action,
            )
        data = {"evidence": _evidence(candidate), "passages": [_excerpt(p) for p in passages]}
        return self._request(prompts.REASON + "\n" + prompts.TASKS[candidate.kind], data, Proposal)

    def challenge(
        self, candidate: Candidate, passage: Passage, proposal: Proposal, redacted_line: str
    ) -> Verdict:
        if not self.generate:
            return Verdict(evidence_id=candidate.key, passage_id=passage.id, accept=True)
        data = {
            "evidence": _evidence(candidate),
            "redacted_line": redacted_line,
            "source": _excerpt(passage),
            "proposal": proposal.model_dump(),
        }
        return self._request(prompts.CRITIC, data, Verdict)
