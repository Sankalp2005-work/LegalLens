"""Resolve local graph evidence without running package managers or fetching registries."""

import json
import tomllib
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace

from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name

from .graph import DependencyGraph, Package
from .repo_loader import read_file


def _expand(graph: DependencyGraph, neighbors: Callable[[Package], set[Package]]) -> None:
    """Only traverse reachable packages, including any declared Go indirect roots."""
    pending = [d.package for d in graph.declarations]
    while pending:
        package = pending.pop()
        if package not in graph.edges:
            graph.edges[package] = neighbors(package)
            pending.extend(graph.edges[package])


def _npm(graph: DependencyGraph, text: str) -> None:
    entries = json.loads(text).get("packages")
    if not isinstance(entries, dict):
        raise ValueError("Expected npm lockfile v2 or v3 with a packages map")

    def lookup(name: str, parent: str = "") -> Package | None:
        # Node looks in the closest node_modules directory, then its ancestors.
        while True:
            path = f"{parent}/node_modules/{name}" if parent else f"node_modules/{name}"
            if path in entries:
                entry = entries[path]
                if entry.get("version"):
                    return Package("npm", entry.get("name", name), entry["version"], path)
                return None
            if not parent:
                return None
            parent = parent.rpartition("node_modules/")[0].rstrip("/")

    root = entries.get("", {})
    for i, declaration in enumerate(graph.declarations):
        package = declaration.package
        section = {
            "runtime": "dependencies",
            "optional": "optionalDependencies",
            "dev": "devDependencies",
            "peer": "peerDependencies",
        }[declaration.scope]
        if (
            declaration.constraint != "direct-url"
            and section in root
            and root[section].get(package.name) != declaration.constraint
        ):
            graph.warnings.append(f"{package.name}: stale npm lock declaration")
            continue
        locked = lookup(package.name)
        if not locked or (package.version and package.version != locked.version):
            graph.warnings.append(f"{package.name}: missing or inconsistent npm lock entry")
            continue
        graph.declarations[i] = replace(declaration, package=locked)

    def neighbors(package: Package) -> set[Package]:
        if not package.location:
            return set()
        entry = entries[package.location]
        optional = set(entry.get("optionalDependencies", {}))
        required = set(entry.get("dependencies", {})) - optional
        for peer in entry.get("peerDependencies", {}):
            if entry.get("peerDependenciesMeta", {}).get(peer, {}).get("optional"):
                optional.add(peer)
            else:
                required.add(peer)
        children = set()
        for name in sorted(required | optional):
            child = lookup(name, package.location)
            if child:
                children.add(child)
            elif name in required:
                graph.warnings.append(f"{package.name}: missing dependency {name}")
        return children

    _expand(graph, neighbors)


def _locked_packages(graph: DependencyGraph, text: str) -> None:
    """Cargo and Python lockfiles both encode explicit package adjacency lists."""
    cargo = graph.manifest.name == "Cargo.toml"
    ecosystem = "cargo" if cargo else "pypi"
    document = tomllib.loads(text)
    rows = document.get("package", document.get("packages"))
    if not isinstance(rows, list):
        raise ValueError("Expected a list of locked packages")
    by_name = defaultdict(list)
    records = {}

    def normalized(name: str) -> str:
        return name if cargo else canonicalize_name(name)

    for row in rows:
        package = Package(ecosystem, normalized(row["name"]), row.get("version"))
        by_name[package.name].append(package)
        records[package] = row

    def reference(ref: str | dict) -> Package:
        if isinstance(ref, str):
            # Cargo adds a version and sometimes a source to disambiguate names.
            name, *rest = ref.split()
            version = rest[0] if rest and not rest[0].startswith("(") else None
        else:
            name, version = ref["name"], ref.get("version")
        return Package(ecosystem, normalized(name), version)

    # A Cargo root record can disambiguate two versions of a direct dependency.
    root_refs: dict[str, set[str]] = defaultdict(set)
    if cargo:
        for root in by_name[graph.project_name]:
            for ref in records[root].get("dependencies", []):
                child = reference(ref)
                if child.version:
                    root_refs[child.name].add(child.version)

    def resolve(package: Package, constraint: str = "") -> Package:
        choices = by_name[package.name]
        if package.version:
            choices = [p for p in choices if p.version == package.version]
        elif not cargo and constraint and constraint != "direct-url":
            spec = SpecifierSet(constraint)
            choices = [p for p in choices if p.version and spec.contains(p.version)]
        if len(choices) == 1:
            return choices[0]
        graph.warnings.append(f"{package.name}: missing or ambiguous lock entry")
        return package

    for i, declaration in enumerate(graph.declarations):
        package = declaration.package
        versions = root_refs.get(package.name)
        if not package.version and versions and len(versions) == 1:
            package = replace(package, version=next(iter(versions)))
        locked = resolve(package, declaration.constraint)
        graph.declarations[i] = replace(declaration, package=locked)

    def neighbors(package: Package) -> set[Package]:
        if package not in records or by_name[package.name].count(package) > 1:
            return set()
        return {resolve(reference(ref)) for ref in records[package].get("dependencies", [])}

    _expand(graph, neighbors)


def _go(graph: DependencyGraph, text: str) -> None:
    # A go.sum checksum does not say which package depended on a module.
    # Read a saved "go mod graph" export, where each line represents one edge.
    adjacency = defaultdict(set)
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 2:
            raise ValueError(f"Invalid Go graph edge at line {number}")
        parent, child = parts
        if "@" not in parent or child.startswith(("go@", "toolchain@")):
            continue  # The main module's requirements already come from go.mod.
        if "@" not in child:
            raise ValueError(f"Missing module version at line {number}")
        source = Package("golang", *parent.rsplit("@", 1))
        adjacency[source].add(Package("golang", *child.rsplit("@", 1)))

    _expand(graph, adjacency.__getitem__)


_LOCKS = {
    "package.json": (("npm-shrinkwrap.json", "package-lock.json"), _npm),
    "requirements.txt": (("pylock.toml", "uv.lock"), _locked_packages),
    "Cargo.toml": (("Cargo.lock",), _locked_packages),
    "go.mod": (("go-mod-graph.txt",), _go),
}
LOCKFILE_NAMES = frozenset(name for names, _ in _LOCKS.values() for name in names)


def resolve_dependencies(graph: DependencyGraph) -> None:
    if not graph.declarations:
        return
    names, load = _LOCKS[graph.manifest.name]
    for name in names:
        path = graph.manifest.with_name(name)
        if path.is_file():
            graph.lockfile = path
            load(graph, read_file(path).decode("utf-8-sig"))
            return
    graph.warnings.append(f"No {' or '.join(names)} found. Transitive edges are unknown.")
