"""Accept public GitHub identifiers only. Never request a user-supplied URL."""

import hashlib
import json
import re
import shutil
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PureWindowsPath
from urllib.parse import quote
from zipfile import BadZipFile, ZipFile

import httpx

MIB = 1024 * 1024
MAX_DOWNLOAD = 25 * MIB
MAX_EXPANDED = 100 * MIB
MAX_FILE = 8 * MIB
MAX_ENTRIES = 5000
MAX_TREE_BYTES = 4 * MIB
MAX_RAW_FILES = 128
DOWNLOAD_LIMIT = "The GitHub archive exceeds 25 MiB. Scan a smaller project or use the local CLI."
ENTRY_LIMIT = "This repository exceeds 5,000 entries. Scan a smaller project or use the local CLI."
FILE_LIMIT = "A scan input exceeds 8 MiB. Use the local CLI to review this repository."
EXPANDED_LIMIT = "The extracted files exceed 100 MiB. Use the local CLI to scan this repository."
UNSAFE_MESSAGE = "This archive contains unsupported links or paths. Try a different repository."
REPOSITORY = re.compile(
    r"https://github\.com/([a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?)/([a-z0-9_.-]{1,104})/?",
    re.ASCII | re.IGNORECASE,
)


class ScanFailure(Exception):
    """Only these controlled messages may be displayed to the user."""


def parse_repository(url: str) -> str:
    match = REPOSITORY.fullmatch(url.strip())
    if match:
        owner, name = match.groups()
        if name.lower().endswith(".git"):
            name = name[:-4]
        if name.strip(".") and len(name) <= 100 and "--" not in owner:
            return f"{owner}/{name}"
    raise ValueError("Enter the public repository root, like https://github.com/owner/repo.")


def _check(response: httpx.Response) -> None:
    if response.status_code in (403, 429):
        raise ScanFailure("GitHub is busy or rate limited. Try again later.")
    if response.status_code in (404, 409, 422):
        raise ScanFailure("Check that the repository is public, exists, and has a default branch.")
    if response.status_code != 200:
        raise ScanFailure("GitHub could not provide this repository. Check the link and try again.")


def _safe_parts(name: str) -> list[str]:
    parts = name.split("/")
    if (
        len(parts) > 64
        or re.search(r'[\x00-\x1f\\:*?"<>|]', name)
        or any(not p or p.endswith((".", " ")) or PureWindowsPath(p).is_reserved() for p in parts)
    ):
        raise ScanFailure(UNSAFE_MESSAGE)
    return parts


def _read_bounded(client: httpx.Client, url: str, limit: int, message: str) -> bytes:
    with client.stream("GET", url, follow_redirects=False) as response:
        _check(response)
        data = bytearray()
        for chunk in response.iter_bytes(64 * 1024):
            if len(data) + len(chunk) > limit:
                raise ScanFailure(message)
            data.extend(chunk)
    return bytes(data)


def _scan_input(path: Path) -> bool:
    # Import the parsers only in the scan child, not the API or queue supervisor.
    from core.ast import tree_sitter_engine
    from core.ingestion import manifest_parser
    from core.ingestion.lockfiles import LOCKFILE_NAMES
    from core.ingestion.repo_loader import EXCLUDED_DIRECTORIES

    if any(part in EXCLUDED_DIRECTORIES for part in path.parts[:-1]):
        return False
    return (
        tree_sitter_engine.supports(path)
        or manifest_parser.supports(path)
        or path.name in LOCKFILE_NAMES
        or path.suffix.lower() in {".txt", ".in"}  # pip requirements includes
    )


def _select_inputs(client: httpx.Client, base: str, sha: str) -> list[dict] | None:
    """Prefer a single ZIP for ordinary projects. Avoid fetching large unrelated assets."""
    tree = json.loads(_read_bounded(
        client, f"{base}/git/trees/{sha}?recursive=1", MAX_TREE_BYTES,
        "The GitHub file list exceeds 4 MiB. Use the local CLI to scan this repository.",
    ))
    if tree.get("truncated"):
        raise ScanFailure("GitHub returned an incomplete file list. Use the local CLI to scan it.")
    if len(tree["tree"]) > MAX_ENTRIES:
        raise ScanFailure(ENTRY_LIMIT)
    files = []
    for item in tree["tree"]:
        _safe_parts(item["path"])
        if item["type"] == "tree" and item["mode"] == "040000":
            continue
        if item["type"] != "blob" or item["mode"] not in {"100644", "100755"}:
            raise ScanFailure(UNSAFE_MESSAGE)
        files.append(item)
    if sum(f["size"] for f in files) <= MAX_DOWNLOAD and all(f["size"] <= MAX_FILE for f in files):
        return None

    inputs = [f for f in files if _scan_input(Path(f["path"]))]
    if any(f["size"] > MAX_FILE for f in inputs):
        raise ScanFailure(FILE_LIMIT)
    # A larger source tree may still fit the normal compressed archive budget.
    if len(inputs) > MAX_RAW_FILES or sum(f["size"] for f in inputs) > MAX_DOWNLOAD:
        return None
    return inputs


def _download_inputs(
    client: httpx.Client, repo: str, sha: str, inputs: list[dict], archive: Path,
) -> None:
    """Fetch only pinned, verified blobs, then reuse the normal offline extraction path."""
    def fetch(item: dict) -> bytes:
        url = f"https://raw.githubusercontent.com/{repo}/{sha}/{quote(item['path'])}"
        mismatch = "GitHub returned unexpected file content. Please retry the scan."
        data = _read_bounded(client, url, item["size"], mismatch)
        # Compare Git's blob ID, including its length-prefixed header.
        digest = hashlib.sha1(f"blob {len(data)}\0".encode(), usedforsecurity=False)
        digest.update(data)
        if len(data) != item["size"] or digest.hexdigest() != item["sha"]:
            raise ScanFailure(mismatch)
        return data

    with ZipFile(archive, "x") as bundle, ThreadPoolExecutor(max_workers=4) as pool:
        for item, data in zip(inputs, pool.map(fetch, inputs)):
            bundle.writestr("source/" + item["path"], data)


def download(repo: str, archive: Path, client: httpx.Client) -> str:
    # HEAD is the default branch. Pin both the archive and all evidence links to its SHA.
    base = f"https://api.github.com/repos/{repo}"
    response = client.get(f"{base}/commits/HEAD", follow_redirects=False)
    _check(response)
    sha = response.json()["sha"]
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ScanFailure("GitHub did not return a valid commit. Please retry.")
    inputs = _select_inputs(client, base, sha)
    if inputs is not None:
        _download_inputs(client, repo, sha, inputs, archive)
        return sha
    with client.stream("GET", f"{base}/zipball/{sha}", follow_redirects=False) as redirect:
        if redirect.status_code != 302:
            _check(redirect)
            raise ScanFailure("GitHub returned an unexpected archive response.")
        url = redirect.headers.get("location", "")
        expected = f"https://codeload.github.com/{repo}/legacy.zip/{sha}"
        if url.lower() != expected.lower():
            raise ScanFailure("GitHub returned an unexpected download address.")
    with client.stream("GET", expected, follow_redirects=False) as response:
        _check(response)
        with archive.open("xb") as output:
            for data in response.iter_bytes(64 * 1024):
                if output.tell() + len(data) > MAX_DOWNLOAD:
                    raise ScanFailure(DOWNLOAD_LIMIT)
                output.write(data)
    return sha


def extract(archive: Path, root: Path) -> None:
    """Copy regular members explicitly. GitHub wraps the tree in one directory."""
    root.mkdir()
    total = 0
    prefix = None
    try:
        with ZipFile(archive) as bundle:
            for count, entry in enumerate(bundle.infolist(), 1):
                total += entry.file_size
                if count > MAX_ENTRIES:
                    raise ScanFailure(ENTRY_LIMIT)
                if entry.file_size > MAX_FILE:
                    raise ScanFailure(FILE_LIMIT)
                if total > MAX_EXPANDED:
                    raise ScanFailure(EXPANDED_LIMIT)
                kind = stat.S_IFMT(entry.external_attr >> 16)
                name = entry.orig_filename.removesuffix("/")
                parts = _safe_parts(name)
                prefix = prefix or parts[0]
                if (
                    kind not in (0, stat.S_IFREG, stat.S_IFDIR)
                    or parts[0] != prefix
                    or (len(parts) == 1 and not entry.is_dir())
                ):
                    raise ScanFailure(UNSAFE_MESSAGE)
                if entry.is_dir():
                    continue
                target = root.joinpath(*parts[1:])
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(entry) as source, target.open("xb") as destination:
                    shutil.copyfileobj(source, destination, 64 * 1024)
    except (BadZipFile, FileExistsError, NotADirectoryError, IsADirectoryError) as error:
        raise ScanFailure(UNSAFE_MESSAGE) from error
