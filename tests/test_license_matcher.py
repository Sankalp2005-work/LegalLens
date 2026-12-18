import json

from core.analyzers.license_matcher import classify, dependencies, match
from core.findings import EvidenceFile, ScanResult
from core.ingestion.manifest_parser import parse_manifest
from core.knowledge_base.corpus import load_corpus
from core.taxonomy import LICENSE_GROUPS


def test_license_expression_choices_and_exceptions():
    assert classify("MIT OR GPL-2.0-only") == set()
    assert classify("(MIT OR GPL-2.0-only) AND MPL-2.0") == {"MPL-2.0"}
    assert classify("GPL-3.0-only WITH Classpath-exception-2.0") is None
    assert classify("LicenseRef-custom") is None
    assert classify("???") is None


def test_every_flagged_license_has_a_matching_source():
    corpus = load_corpus()
    for group, names in LICENSE_GROUPS.items():
        for name in names:
            found = match(name, EvidenceFile("file.py", "digest"), 1)
            assert len(found) == int(group != "permissive")
            for candidate in found:
                assert any(
                    p.authority == name and candidate.reference in p.quote.lower() for p in corpus
                )


def test_only_reachable_dependency_licenses_are_reported(tmp_path):
    manifest = tmp_path / "package.json"
    manifest.write_text('{"dependencies":{"a":"^1"}}')
    packages = {
        "node_modules/a": {"version": "1.0.0", "license": "MIT", "dependencies": {"b": "1"}},
        "node_modules/b": {"version": "1.0.0", "license": "AGPL-3.0-only"},
        "node_modules/unused": {"version": "1.0.0", "license": "GPL-3.0-only"},
    }
    lock = tmp_path / "package-lock.json"
    lock.write_text(json.dumps({"packages": packages}, indent=2))
    result = ScanResult("local")
    (item,) = dependencies(parse_manifest(manifest), tmp_path, result)
    assert item.authority == "AGPL-3.0-only"
    assert "AGPL-3.0-only" in lock.read_text().splitlines()[item.line - 1]
    assert len(result.notices) == 2
