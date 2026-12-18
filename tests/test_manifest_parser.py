import json
from pathlib import Path

import pytest

from core.ingestion.graph import Package
from core.ingestion.manifest_parser import parse_manifest, parse_repository


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_npm_nearest_installation_cycles_and_optional_peers(tmp_path):
    manifest = write(
        tmp_path / "package.json",
        json.dumps(
            {
                "dependencies": {"@org/app": "^1"},
                "devDependencies": {"other": "2.0.0"},
            }
        ),
    )
    entries = {
        "node_modules/@org/app": {
            "version": "1.2.3",
            "dependencies": {"shared": "^1"},
            "peerDependencies": {"not-installed": "*"},
            "peerDependenciesMeta": {"not-installed": {"optional": True}},
        },
        "node_modules/@org/app/node_modules/shared": {
            "version": "1.0.0",
            "dependencies": {"tail": "1"},
        },
        "node_modules/tail": {"version": "1.0.0", "dependencies": {"@org/app": "1"}},
        "node_modules/other": {"version": "2.0.0", "dependencies": {"shared": "^2"}},
        "node_modules/shared": {"version": "2.0.0"},
        "node_modules/unused": {"version": "1.0.0"},
    }
    write(tmp_path / "package-lock.json", json.dumps({"lockfileVersion": 3, "packages": entries}))
    graph = parse_manifest(manifest)
    app, other = graph.declarations
    assert app.package.purl == "pkg:npm/%40org/app@1.2.3"
    assert app.constraint == "^1"
    assert other.scope == "dev"
    assert {p.purl for p in graph.descendants(app.package)} == {
        "pkg:npm/shared@1.0.0",
        "pkg:npm/tail@1.0.0",
    }
    assert {p.purl for p in graph.descendants(other.package)} == {"pkg:npm/shared@2.0.0"}
    assert len(graph.transitive) == 3
    assert not graph.warnings


def test_stale_npm_lock_does_not_override_manifest(tmp_path):
    manifest = write(tmp_path / "package.json", '{"dependencies":{"a":"^2"}}')
    write(
        tmp_path / "package-lock.json",
        json.dumps(
            {
                "packages": {
                    "": {"dependencies": {"a": "^1"}},
                    "node_modules/a": {"version": "1.0.0"},
                }
            }
        ),
    )
    graph = parse_manifest(manifest)
    assert graph.direct == {Package("npm", "a")}
    assert "stale" in graph.warnings[0]


def test_python_includes_markers_extras_hashes_and_private_url(tmp_path):
    manifest = write(
        tmp_path / "requirements.txt",
        (
            "# exported\n-r nested.txt\n-r ../outside.txt\n"
            "Example_Lib[fast]==1.2 ; python_version >= '3.11' \\\n"
            "    --hash=sha256:0123\n"
            "private @ https://user:secret@example.invalid/pkg.whl\n"
        ),
    )
    write(tmp_path / "nested.txt", "-r requirements.txt\nAnother>=2  # comment\n")
    graph = parse_manifest(manifest)
    assert len(graph.declarations) == 3
    entry = graph.declarations[0]
    assert entry.package.purl == "pkg:pypi/example-lib@1.2"
    assert entry.marker == 'python_version >= "3.11"'
    assert entry.extras == ("fast",)
    assert Package("pypi", "another") in graph.direct
    assert "secret" not in repr(graph)
    assert "external" in graph.warnings[0]
    assert not graph.transitive


@pytest.mark.parametrize(
    ("filename", "table"), [("pylock.toml", "packages"), ("uv.lock", "package")]
)
def test_python_transitive_graph_and_version_selection(tmp_path, filename, table):
    manifest = write(tmp_path / "requirements.txt", "client>=2\n")
    write(
        tmp_path / filename,
        f"""
[[{table}]]
name = "client"
version = "1.0"
[[{table}]]
name = "client"
version = "2.0"
dependencies = [{{name="http_lib"}}]
[[{table}]]
name = "http-lib"
version = "1.3"
dependencies = [{{name="certs", version="1.1"}}]
[[{table}]]
name = "certs"
version = "1.1"
""",
    )
    graph = parse_manifest(manifest)
    assert graph.direct == {Package("pypi", "client", "2.0")}
    assert graph.transitive == {Package("pypi", "http-lib", "1.3"), Package("pypi", "certs", "1.1")}
    assert not graph.warnings


def test_cargo_renamed_dependencies_targets_and_versioned_edges(tmp_path):
    manifest = write(
        tmp_path / "Cargo.toml",
        """
[package]
name = "example"
version = "0.1.0"
[dependencies]
lib = {package="actual", version="1.2"}
[dev-dependencies]
tool = "=3.0.0"
[target.'cfg(windows)'.build-dependencies]
win = "1"
""",
    )
    write(
        tmp_path / "Cargo.lock",
        """
version = 4
[[package]]
name = "example"
version = "0.1.0"
dependencies = ["actual 1.3.2", "tool", "win"]
[[package]]
name = "actual"
version = "2.0.0"
[[package]]
name = "actual"
version = "1.3.2"
dependencies = ["nested 2.1.0 (registry+https://example.invalid)"]
[[package]]
name = "nested"
version = "2.1.0"
[[package]]
name = "nested"
version = "1.0.0"
[[package]]
name = "tool"
version = "3.0.0"
[[package]]
name = "win"
version = "1.0.0"
""",
    )
    graph = parse_manifest(manifest)
    lib, dev, build = graph.declarations
    assert lib.package.purl == "pkg:cargo/actual@1.3.2"
    assert lib.constraint == "1.2"
    assert dev.scope == "dev"
    assert (build.scope, build.marker) == ("build", "cfg(windows)")
    assert graph.transitive == {Package("cargo", "nested", "2.1.0")}


def test_ambiguous_lock_records_do_not_invent_edges(tmp_path):
    manifest = write(tmp_path / "requirements.txt", "client\n")
    write(
        tmp_path / "uv.lock",
        """
[[package]]
name = "client"
version = "1.0"
dependencies = [{name = "one"}]
[[package]]
name = "client"
version = "2.0"
dependencies = [{name = "two"}]
""",
    )
    graph = parse_manifest(manifest)
    assert graph.direct == {Package("pypi", "client")}
    assert not graph.transitive
    assert "ambiguous" in graph.warnings[0]


def test_bad_lockfile_error_identifies_the_file(tmp_path):
    manifest = write(tmp_path / "package.json", '{"dependencies":{"x":"^1"}}')
    write(tmp_path / "package-lock.json", '{"packages":null}')
    with pytest.raises(ValueError, match="package-lock.json"):
        parse_manifest(manifest)


def test_go_indirect_does_not_imply_a_parent(tmp_path):
    manifest = write(
        tmp_path / "go.mod",
        """module example.com/project
go 1.22
require example.com/one v1.1.0
require (
    example.com/two v1.2.0 // indirect
    example.com/three v1.0.0
)
""",
    )
    write(tmp_path / "go.sum", "example.com/unrelated v1.0.0 h1:whatever")
    graph = parse_manifest(manifest)
    one = Package("golang", "example.com/one", "v1.1.0")
    assert one.purl == "pkg:golang/example.com/one@v1.1.0"
    assert len(graph.direct) == 2
    assert graph.transitive == {Package("golang", "example.com/two", "v1.2.0")}
    assert not graph.edges and graph.warnings
    write(
        tmp_path / "go-mod-graph.txt",
        """example.com/project example.com/one@v1.1.0
example.com/one@v1.1.0 example.com/two@v1.2.0
example.com/two@v1.2.0 example.com/four@v1.0.0
example.com/one@v1.1.0 go@1.22
""",
    )
    graph = parse_manifest(manifest)
    assert {p.name for p in graph.descendants(one)} == {"example.com/two", "example.com/four"}


def test_repository_isolates_projects_and_skips_generated_directories(tmp_path):
    for folder in ("client", "tools", "node_modules/pkg", ".local/retired-web", ".venv", "target"):
        write(tmp_path / folder / "package.json", '{"dependencies":{"app":"^1"}}')
    graphs = parse_repository(tmp_path)
    assert [g.manifest.parent.name for g in graphs] == ["client", "tools"]
    assert all(g.warnings and not g.lockfile for g in graphs)


@pytest.mark.parametrize(
    ("filename", "text"),
    [
        ("go.mod", "require (\nbad\n"),
        ("Cargo.toml", "[dependencies"),
        ("package.json", '{"dependencies": null}'),
        ("unknown.yaml", "test"),
    ],
)
def test_invalid_inputs_have_path_context(tmp_path, filename, text):
    with pytest.raises(ValueError, match=filename):
        parse_manifest(write(tmp_path / filename, text))
