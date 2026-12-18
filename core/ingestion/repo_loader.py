"""Read a local checkout without following links or executing project tools."""

import os
from collections.abc import Iterator
from pathlib import Path
from stat import FILE_ATTRIBUTE_REPARSE_POINT

EXCLUDED_DIRECTORIES = {
    ".git",
    ".hg",
    ".svn",
    ".local",
    ".venv",
    "venv",
    "__pycache__",
    ".tox",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    "dist",
    "build",
    "target",
    "vendor",
}


def is_link(path: Path) -> bool:
    # Windows junctions are reparse points but are not necessarily symlinks.
    return path.is_symlink() or (
        os.name == "nt" and bool(path.lstat().st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT)
    )


def _raise(error: OSError) -> None:
    raise error


def iter_files(root: Path | str) -> Iterator[Path]:
    """Yield regular files in a stable order, skipping generated and vendored trees."""
    directory = Path(root).resolve(strict=True)
    if not directory.is_dir():
        raise NotADirectoryError(directory)
    for parent, directories, files in os.walk(directory, onerror=_raise):
        base = Path(parent)
        directories[:] = sorted(
            name for name in directories
            if name not in EXCLUDED_DIRECTORIES and not is_link(base / name)
        )
        for name in sorted(files):
            path = base / name
            if not is_link(path) and path.is_file():
                yield path


def read_file(path: Path) -> bytes:
    if is_link(path) or not path.is_file():
        raise ValueError(f"Expected a regular file: {path.name}")
    return path.read_bytes()
