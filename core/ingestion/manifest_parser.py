"""Parse repository manifests as data and attach locally evidenced dependencies."""

import json
import re
import tomllib
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from .graph import Declaration, DependencyGraph, Package
from .lockfiles import resolve_dependencies
from .repo_loader import is_link, iter_files, read_file


def _npm(graph: DependencyGraph, text: str) -> None:
    document = json.loads(text)
    graph.project_name = document.get("name", "")
    sections = {
        "dependencies": "runtime",
        "devDependencies": "dev",
        "optionalDependencies": "optional",
        "peerDependencies": "peer",
    }
    for key, scope in sections.items():
        for name, constraint in document.get(key, {}).items():
            if not name or not isinstance(constraint, str):
                raise ValueError(f"Invalid {key} entry")
            if key == "dependencies" and name in document.get("optionalDependencies", {}):
                continue  # npm optionalDependencies overrides dependencies.
            exact = re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][\w.+-]+)?", constraint)
            package = Package("npm", name, constraint if exact else None)
            graph.declarations.append(
                Declaration(package, "direct-url" if "://" in constraint else constraint, scope)
            )


def _python(graph: DependencyGraph, text: str) -> None:
    base = graph.manifest.parent.resolve()
    seen = {graph.manifest.resolve()}
    pending = [(graph.manifest, text)]
    while pending:
        path, content = pending.pop()
        for number, raw in enumerate(re.sub(r"\\\r?\n", " ", content).splitlines(), 1):
            line = re.sub(r"(^|\s+)#.*", "", raw).strip()
            if not line:
                continue
            location = f"{path.name}:{number}"
            include = re.fullmatch(r"(?:-r\s*|--requirement[= ]+)(.+)", line)
            if include:
                relative = Path(include[1].strip("'\""))
                if relative.anchor or ".." in relative.parts or "://" in include[1]:
                    graph.warnings.append(f"{location}: external requirements file skipped")
                    continue
                child = path.parent / relative
                if (
                    not child.is_file()
                    or is_link(child)
                    or not child.resolve().is_relative_to(base)
                ):
                    graph.warnings.append(f"{location}: inaccessible requirements file")
                elif child.resolve() not in seen:
                    seen.add(child.resolve())
                    pending.append((child, read_file(child).decode("utf-8-sig")))
                continue
            # Never evaluate pip options or include a possibly credentialed URL in warnings.
            if line == ".":
                graph.warnings.append(
                    "Local project dependencies from pyproject.toml are not expanded."
                )
                continue
            if line.startswith("-"):
                graph.warnings.append(f"{location}: pip directive skipped")
                continue
            try:
                req = Requirement(re.split(r"\s+--hash[= ]", line, maxsplit=1)[0])
            except InvalidRequirement:
                graph.warnings.append(f"{location}: unsupported requirement")
                continue
            pinned = next(
                (s.version for s in req.specifier if s.operator == "==" and "*" not in s.version),
                None,
            )
            graph.declarations.append(
                Declaration(
                    Package("pypi", canonicalize_name(req.name), pinned),
                    "direct-url" if req.url else str(req.specifier),
                    marker=str(req.marker or ""),
                    extras=tuple(sorted(req.extras)),
                )
            )


def _cargo(graph: DependencyGraph, text: str) -> None:
    document = tomllib.loads(text)
    graph.project_name = document.get("package", {}).get("name", "")
    tables = {"dependencies": "runtime", "dev-dependencies": "dev", "build-dependencies": "build"}
    targets = {"": document, **document.get("target", {})}
    for target, sections in targets.items():
        for table, scope in tables.items():
            for alias, spec in sections.get(table, {}).items():
                if isinstance(spec, str):
                    spec = {"version": spec}
                name = spec.get("package", alias)
                constraint = spec.get("version", "")
                if not isinstance(constraint, str) or not isinstance(name, str) or not name:
                    raise ValueError(f"Invalid {table} entry")
                if spec.get("workspace"):
                    graph.warnings.append(f"{alias}: inherited workspace declaration")
                version = constraint[1:] if constraint.startswith("=") else None
                graph.declarations.append(
                    Declaration(
                        Package("cargo", name, version),
                        constraint,
                        "optional" if spec.get("optional") and scope == "runtime" else scope,
                        marker=target,
                    )
                )


def _go(graph: DependencyGraph, text: str) -> None:
    block = False
    for number, raw in enumerate(text.splitlines(), 1):
        code, _, comment = raw.partition("//")
        parts = code.split()
        if not parts:
            continue
        if not block:
            if parts[0] == "module" and len(parts) == 2:
                graph.project_name = parts[1].strip('"')
            if parts[0] in {"replace", "exclude"}:
                graph.warnings.append(f"go.mod:{number}: {parts[0]} directive needs review")
            if parts[0] != "require":
                continue
            parts = parts[1:]
            if parts == ["("]:
                block = True
                continue
        elif parts == [")"]:
            block = False
            continue
        if len(parts) != 2 or not parts[1].startswith("v"):
            raise ValueError(f"Malformed require directive at line {number}")
        name, version = parts
        package = Package("golang", name.strip('"'), version)
        scope = "indirect" if comment.strip().startswith("indirect") else "runtime"
        graph.declarations.append(Declaration(package, version, scope))
    if block:
        raise ValueError("Unclosed require block")


_PARSERS = {"package.json": _npm, "requirements.txt": _python, "Cargo.toml": _cargo, "go.mod": _go}


def supports(path: Path) -> bool:
    return path.name in _PARSERS


def parse_manifest(path: str | Path) -> DependencyGraph:
    """Extract declarations and resolve reachable edges from adjacent lock data."""
    path = Path(path)
    if path.name not in _PARSERS:
        raise ValueError(f"Unsupported manifest: {path.name}")
    graph = DependencyGraph(path)
    try:
        _PARSERS[path.name](graph, read_file(path).decode("utf-8-sig"))
        resolve_dependencies(graph)
    except (ValueError, TypeError, AttributeError, KeyError) as error:
        source = graph.lockfile or path
        raise ValueError(f"Invalid dependency data for {source.name}: {error}") from error
    return graph


def parse_repository(root: str | Path) -> list[DependencyGraph]:
    """Keep dependencies from separate projects in a checkout isolated."""
    return [parse_manifest(path) for path in iter_files(root) if path.name in _PARSERS]
