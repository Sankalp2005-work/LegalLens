from core.analyzers.pii_flow_analyzer import analyze
from core.ast.tree_sitter_engine import parse_source
from core.findings import EvidenceFile


def test_logging_is_distinct_from_using_a_token_for_authentication():
    parsed = parse_source(
        """def f(auth_token):
    requests.get(url, headers={"Authorization":auth_token})
    alias = auth_token
    logging.error(alias)
""",
        "x.py",
    )
    (item,) = analyze(parsed, EvidenceFile("x.py", "hash"))
    assert (item.rule, item.source_line, item.line) == ("credential-log", 1, 4)


def test_http_data_minimization():
    parsed = parse_source("function post(email: string) { fetch(url, {body: email}) }", "x.ts")
    (item,) = analyze(parsed, EvidenceFile("x.ts", "hash"), "CCPA")
    assert (item.rule, item.reference) == ("personal-http", "1798.100(c)")
