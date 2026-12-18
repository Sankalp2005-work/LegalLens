import stat
from zipfile import ZipFile, ZipInfo

import httpx
import pytest

from api import repository
from api.repository import ScanFailure, download, extract, parse_repository

SHA = "a" * 40


@pytest.mark.parametrize("url", [
    "", "http://github.com/me/repo", "https://user@github.com/me/repo",
    "https://github.com:443/me/repo", "https://github.com.evil.example/me/repo",
    "https://github.com/me/repo/tree/main", "https://github.com/me/repo?token=abc",
    "https://github.com/me/..", "https://github.com/me/%2e%2e", "https://github.com/me/.git",
    "https://github.com/me/repo#hash", "https://github.com/me//repo",
])
def test_invalid_link(url):
    with pytest.raises(ValueError):
        parse_repository(url)


def test_download_only_pinned_archive(tmp_path):
    repo = parse_repository("  https://GitHub.com/Me/hello.js.git/  ")
    assert repo == "Me/hello.js"
    base = "https://api.github.com/repos/Me/hello.js"
    target = f"https://codeload.github.com/{repo}/legacy.zip/{SHA}"
    responses = {
        f"{base}/commits/HEAD": httpx.Response(200, json={"sha": SHA}),
        f"{base}/zipball/{SHA}": httpx.Response(302, headers={"location": target}),
        target: httpx.Response(200, content=b"zip data"),
    }
    with httpx.Client(transport=httpx.MockTransport(lambda req: responses.pop(str(req.url)))) as client:
        assert download(repo, tmp_path / "data", client) == SHA
    assert not responses
    assert (tmp_path / "data").read_bytes() == b"zip data"


def test_redirect_and_download_limits(tmp_path, monkeypatch):
    def route(request):
        if request.url.path.endswith("/HEAD"):
            return httpx.Response(200, json={"sha": SHA})
        if request.url.host == "api.github.com":
            return httpx.Response(302, headers={"Location": destination})
        assert request.url.host == "codeload.github.com"
        return httpx.Response(200, content=b"too much")

    destination = "https://unapproved.example/file"
    with httpx.Client(transport=httpx.MockTransport(route)) as client:
        with pytest.raises(ScanFailure, match="unexpected download"):
            download("a/b", tmp_path / "file", client)
        destination = f"https://codeload.github.com/a/b/legacy.zip/{SHA}"
        monkeypatch.setattr(repository, "MAX_DOWNLOAD", 3)
        with pytest.raises(ScanFailure, match="exceeds"):
            download("a/b", tmp_path / "file", client)


@pytest.mark.parametrize("name", [
    "root/../escape", "root/sub/../../escape", "/abs", "root/C:/escape",
    "root/CON", "root/stream:other", "root\\evil", "root/link", "root/a./file",
])
def test_reject_unsafe_member(tmp_path, name):
    info = ZipInfo(name)
    # Preserve the literal archive separator even when writing the fixture on Windows.
    info.filename = name
    if name == "root/link":
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
    with ZipFile(tmp_path / "download", "w") as bundle:
        bundle.writestr(info, "outside")
    with pytest.raises(ScanFailure):
        extract(tmp_path / "download", tmp_path / "source")
    assert not (tmp_path / "escape").exists()


def test_limits_on_extracted_data(tmp_path, monkeypatch):
    archive = tmp_path / "download"
    with ZipFile(archive, "w") as bundle:
        bundle.writestr("owner-sha/a/b.txt", b"one")
        bundle.writestr("owner-sha/filename", b"two")
    extract(archive, tmp_path / "normal")
    assert (tmp_path / "normal/a/b.txt").read_bytes() == b"one"
    for limit, value in (("MAX_EXPANDED", 5), ("MAX_FILE", 2), ("MAX_ENTRIES", 1)):
        with monkeypatch.context() as patch:
            patch.setattr(repository, limit, value)
            with pytest.raises(ScanFailure, match="exceeds"):
                extract(archive, tmp_path / limit)
