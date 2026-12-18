"""Accept public GitHub identifiers only. Never request a user-supplied URL."""

import re
import shutil
import stat
from pathlib import Path, PureWindowsPath
from zipfile import BadZipFile, ZipFile

import httpx

MIB = 1024 * 1024
MAX_DOWNLOAD = 25 * MIB
MAX_EXPANDED = 100 * MIB
MAX_FILE = 8 * MIB
MAX_ENTRIES = 5000
LIMIT_MESSAGE = "This repository exceeds the scan limits. Try a smaller repository."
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


def download(repo: str, archive: Path, client: httpx.Client) -> str:
    # HEAD is the default branch. Pin both the archive and all evidence links to its SHA.
    base = f"https://api.github.com/repos/{repo}"
    response = client.get(f"{base}/commits/HEAD", follow_redirects=False)
    _check(response)
    sha = response.json()["sha"]
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ScanFailure("GitHub did not return a valid commit. Please retry.")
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
                    raise ScanFailure(LIMIT_MESSAGE)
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
                if count > MAX_ENTRIES or total > MAX_EXPANDED or entry.file_size > MAX_FILE:
                    raise ScanFailure(LIMIT_MESSAGE)
                kind = stat.S_IFMT(entry.external_attr >> 16)
                name = entry.orig_filename.removesuffix("/")
                parts = name.split("/")
                prefix = prefix or parts[0]
                if (
                    kind not in (0, stat.S_IFREG, stat.S_IFDIR)
                    or parts[0] != prefix
                    or (len(parts) == 1 and not entry.is_dir())
                    or len(parts) > 64
                    or re.search(r'[\x00-\x1f\\:*?"<>|]', name)
                    or any(
                        not p or p.endswith((".", " ")) or PureWindowsPath(p).is_reserved()
                        for p in parts
                    )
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
