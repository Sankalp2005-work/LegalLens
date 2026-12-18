from pathlib import Path

import pytest

from core.ast.data_flow_tracker import Flow, Sink, Source, track_data_flow
from core.ast.tree_sitter_engine import parse_file, parse_source, parse_sources
from core.taxonomy import SOURCE_LANGUAGES


def test_python_imports_type_hints_and_http_alias():
    parsed = parse_source(
        """import logging as log, os
from requests import post as send

def submit(value: EmailStr, auth_token: str):
    payload = {"contact": value}
    send("https://example.invalid", json=payload)
    log.warning("token: %s", auth_token)
""",
        "sample.py",
    )
    assert not parsed.has_errors
    assert parsed.language == "python"
    assert [(i.module, i.member, i.alias) for i in parsed.imports] == [
        ("logging", "", "log"),
        ("os", "", "os"),
        ("requests", "post", "send"),
    ]
    assert [(b.name, b.line, b.annotation) for b in parsed.bindings] == [
        ("value", 4, "EmailStr"),
        ("auth_token", 4, "str"),
        ("payload", 5, ""),
    ]
    assert parsed.calls[0].references == ("payload",)
    assert track_data_flow(parsed).flows == [
        Flow(Source("value", "email", 4), Sink("send", "http", 6)),
        Flow(Source("auth_token", "auth_token", 4), Sink("log.warning", "log", 7)),
    ]


def test_javascript_imports_destructuring_and_optional_chaining():
    parsed = parse_source(
        """import {post as publish} from 'axios';
const client = require('axios');
const {email, ssn} = user;
publish('/api', {email});
console?.log(ssn);
client.post('/api', {email: 'redacted'});
""",
        "module.js",
    )
    assert [item.module for item in parsed.imports] == ["axios", "axios"]
    assert [b.name for b in parsed.bindings] == ["client", "email", "ssn"]
    result = track_data_flow(parsed)
    assert [s.kind for s in result.sinks] == ["http", "log", "http"]
    assert [(f.source.category, f.sink.line) for f in result.flows] == [("email", 4), ("ssn", 5)]


def test_typescript_annotated_parameters_and_template_strings():
    parsed = parse_source(
        """import api from 'axios';
export function submit(id: Aadhaar, other?: string) {
  const key: AuthToken = getKey();
  console.info(`id=${id}`);
  api.post('/api', {headers: {Authorization: key}});
}
""",
        "app.ts",
    )
    assert not parsed.has_errors
    assert [(b.name, b.annotation) for b in parsed.bindings] == [
        ("id", "Aadhaar"),
        ("other", "string"),
        ("key", "AuthToken"),
    ]
    result = track_data_flow(parsed)
    assert [(f.source.category, f.sink.line) for f in result.flows] == [
        ("aadhaar", 4),
        ("auth_token", 5),
    ]


def test_aliases_stop_at_reassignment_and_function_boundaries():
    parsed = parse_source(
        """def one(email):
    alias = email
    print(alias)
    alias = "clean"
    print(alias)
    other = email

def two(other):
    print(other)
""",
        "one.py",
    )
    result = track_data_flow(parsed)
    assert len(result.sinks) == 3
    assert result.flows == [Flow(Source("email", "email", 1), Sink("print", "log", 3))]


def test_multiple_events_on_one_line_preserve_order():
    parsed = parse_source(
        "const fn = authToken => { let x = authToken; fetch(url, x); x = null; console.log(x) }",
        "api.mjs",
    )
    result = track_data_flow(parsed)
    assert [f.sink.name for f in result.flows] == ["fetch"]
    assert result.sources == [Source("authToken", "auth_token", 1)]


def test_literals_comments_and_keyword_names_do_not_create_flows():
    parsed = parse_source(
        """# email = read(); requests.post(email)
def f(email):
    logger.info("email and ssn")
    print("fictional-private-value")
    requests.post(url, email="safe")
    cache.get(email)
""",
        "test.py",
    )
    result = track_data_flow(parsed)
    assert len(result.sinks) == 3
    assert not result.flows
    assert "fictional-private-value" not in repr(parsed)


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("component.tsx", "const Form = ({phone}: Props) => <label>{phone}</label>;"),
        ("component.jsx", "const Form = ({phone}) => <label>{phone}</label>;"),
        ("module.cjs", "const phone = getPhone();"),
        ("module.mts", "const phone: string = getPhone();"),
        ("module.py", "phone = get_phone()"),
    ],
)
def test_supported_file_types(name, source):
    parsed = parse_source(source, name)
    assert parsed.language in SOURCE_LANGUAGES
    assert not parsed.has_errors
    assert track_data_flow(parsed).sources == [Source("phone", "phone", 1)]


def test_syntax_error_is_visible_and_valid_nodes_are_preserved():
    parsed = parse_source(
        "const ssn = value;\nconsole.log(ssn);\nfunction incomplete(", "broken.js"
    )
    assert parsed.has_errors
    assert parsed.calls[0].name == "console.log"


@pytest.mark.parametrize("name", ["widget.jsx", "widget.tsx"])
def test_plain_ampersand_in_jsx_text_preserves_expressions_and_positions(name):
    source = (
        "const email = user.email;\n"
        "const label = <div>Drag & drop or <span>browse</span></div>;\n"
        "const other = <p>Read & write {enabled && console.log(email)}</p>;"
    )
    parsed = parse_source(source, name)
    assert not parsed.has_errors
    call, = parsed.calls
    assert (call.name, call.line, call.offset) == ("console.log", 3, source.index(")}</p>") + 1)
    assert parse_source("const x = <p>Drag & drop {flag & }</p>;", name).has_errors
    assert parse_source("const x = <p>Drag & drop</p>; const y = ;", name).has_errors


def test_qualified_import_and_lambda_parameter():
    parsed = parse_source(
        "import urllib.request\nsend = lambda email: urllib.request.urlopen(email)", "api.py"
    )
    assert track_data_flow(parsed).flows == [
        Flow(Source("email", "email", 2), Sink("urllib.request.urlopen", "http", 2))
    ]


def test_walk_is_read_only_and_ignores_generated_trees(tmp_path: Path):
    target = tmp_path / "item.py"
    target.write_text("raise RuntimeError('should not execute')", encoding="utf-8")
    (tmp_path / "document.txt").write_text("not code", encoding="utf-8")
    (tmp_path / ".local").mkdir()
    (tmp_path / ".local" / "archived.py").write_text("print(email)", encoding="utf-8")
    assert [item.path for item in parse_sources(tmp_path)] == [target]
    with pytest.raises(ValueError, match="Unsupported source"):
        parse_file(tmp_path / "document.txt")
