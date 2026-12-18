"""Repository evidence for dependency declarations and package-to-package edges."""

from dataclasses import dataclass, field
from pathlib import Path

from packageurl import PackageURL


@dataclass(frozen=True)
class Package:
    ecosystem: str
    name: str
    version: str | None = None
    # Two npm installations of the same version can resolve different peers.
    location: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip() or self.name.endswith("/"):
            raise ValueError("Invalid package name")
        if self.version is not None and not isinstance(self.version, str):
            raise ValueError(f"Invalid version for {self.name}")

    @property
    def purl(self) -> str:
        namespace, _, name = self.name.rpartition("/")
        return PackageURL(
            type=self.ecosystem, namespace=namespace or None, name=name, version=self.version
        ).to_string()


@dataclass(frozen=True)
class Declaration:
    package: Package
    constraint: str = ""
    scope: str = "runtime"
    marker: str = ""
    extras: tuple[str, ...] = ()


@dataclass
class DependencyGraph:
    manifest: Path
    project_name: str = ""
    declarations: list[Declaration] = field(default_factory=list)
    edges: dict[Package, set[Package]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    lockfile: Path | None = None

    @property
    def direct(self) -> set[Package]:
        return {d.package for d in self.declarations if d.scope != "indirect"}

    @property
    def transitive(self) -> set[Package]:
        """Include known indirect requirements even when their parent is unknown."""
        packages = {d.package for d in self.declarations}
        for children in self.edges.values():
            packages.update(children)
        return packages - self.direct

    def descendants(self, package: Package) -> set[Package]:
        """Walk reachable packages once, including across cycles and shared subtrees."""
        visited = {package}
        pending = [package]
        while pending:
            for child in self.edges.get(pending.pop(), ()):
                if child not in visited:
                    visited.add(child)
                    pending.append(child)
        return visited - {package}
