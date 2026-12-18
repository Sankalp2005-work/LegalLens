import json
from dataclasses import replace
from datetime import date

import pytest

from core.analyzers.pii_flow_analyzer import analyze
from core.ast.tree_sitter_engine import parse_source
from core.findings import EvidenceFile
from core.knowledge_base.corpus import load_corpus
from core.reasoning.compliance_llm import ComplianceLLM, ReasoningError
from core.reasoning.critic_gate import VerificationError, verify

TODAY = date(2026, 12, 17)


def examples(root):
    raw = b"def foo(email):\n    print(email, 'secret-literal')"
    source = root / "src.py"
    source.write_bytes(raw)
    (candidate,) = analyze(parse_source(raw, source), EvidenceFile.snapshot(root, source, raw))
    p = next(p for p in load_corpus() if p.authority == "GDPR" and p.section == candidate.reference)
    return candidate, p


def test_live_protocol_requires_two_matching_decisions_and_redacts_code(tmp_path):
    candidate, p = examples(tmp_path)
    calls = []

    def generate(prompt, payload):
        calls.append(json.loads(payload))
        response = {"evidence_id": candidate.key, "passage_id": p.id}
        if len(calls) == 1:
            return json.dumps(dict(response, review=True, reason="Review"))
        return json.dumps(dict(response, accept=True))

    model = ComplianceLLM(generate)
    proposal = model.propose(candidate, [p])
    assert verify(tmp_path, candidate, proposal, [p], {p.id: p}, TODAY, model)
    assert len(calls) == 2
    assert "secret-literal" not in repr(calls)
    assert calls[1]["source"]["quote"] == p.quote


def test_critic_rejects_changed_source_and_invented_or_stale_citations(tmp_path):
    c, p = examples(tmp_path)
    model = ComplianceLLM()
    proposal = model.propose(c, [p])

    def check():
        return verify(tmp_path, c, proposal, [p], {p.id: p}, TODAY, model)

    assert check()
    for bad in [
        replace(p, quote="fabricated"),
        replace(p, authority="Stripe"),
        replace(p, effective_from="2099-01-01"),
    ]:
        with pytest.raises(VerificationError):
            verify(
                tmp_path,
                c,
                model.propose(c, [bad]),
                [bad],
                {bad.id: bad} if bad.quote != "fabricated" else {p.id: p},
                TODAY,
                model,
            )
    with pytest.raises(VerificationError):
        verify(tmp_path, c, proposal, [], {p.id: p}, TODAY, model)
    with pytest.raises(VerificationError):
        verify(
            tmp_path,
            c,
            proposal.model_copy(update={"evidence_id": "invented"}),
            [p],
            {p.id: p},
            TODAY,
            model,
        )
    (tmp_path / "src.py").write_text("pass")
    with pytest.raises(VerificationError):
        check()


def test_live_veto_and_bad_json(tmp_path):
    c, p = examples(tmp_path)
    model = ComplianceLLM(lambda *_: "no json")
    with pytest.raises(ReasoningError):
        model.propose(c, [p])
    proposal = ComplianceLLM().propose(c, [p])
    veto = ComplianceLLM(
        lambda *_: json.dumps({"accept": False, "evidence_id": c.key, "passage_id": p.id})
    )
    assert verify(tmp_path, c, proposal, [p], {p.id: p}, TODAY, veto) is None
