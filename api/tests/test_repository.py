import hashlib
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
        f"{base}/git/trees/{SHA}?recursive=1": httpx.Response(200, json={"tree": []}),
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
        if "/git/trees/" in request.url.path:
            return httpx.Response(200, json={"tree": []})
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
        with pytest.raises(ScanFailure, match="25 MiB"):
            download("a/b", tmp_path / "file", client)


def _blob(path, content=b""):
    oid = hashlib.sha1(f"blob {len(content)}\0".encode() + content, usedforsecurity=False)
    return {
        "type": "blob", "mode": "100644", "path": path, "size": len(content),
        "sha": oid.hexdigest(),
    }


def _large_repo(items, respond, *, truncated=False):
    def route(request):
        url = str(request.url)
        if url == "https://api.github.com/repos/a/b/commits/HEAD":
            return httpx.Response(200, json={"sha": SHA})
        if url == f"https://api.github.com/repos/a/b/git/trees/{SHA}?recursive=1":
            media = dict(_blob("recording.wav"), size=130 * repository.MIB)
            return httpx.Response(200, json={"tree": [media, *items], "truncated": truncated})
        assert url.startswith(f"https://raw.githubusercontent.com/a/b/{SHA}/")
        return respond(request)

    return httpx.Client(transport=httpx.MockTransport(route))


def test_fetch_pinned_scan_inputs_without_media(tmp_path):
    files = {
        "main.py": b"print(1)", "app/test #1.tsx": b"const x = 1",
        "app/package.json": b"{}", "app/package-lock.json": b"{}",
        "requirements.txt": b"-r deps/base.in", "deps/base.in": b"click==8.0",
        "Cargo.lock": b"", "go-mod-graph.txt": b"", "uv.lock": b"",
    }
    items = [_blob(path, data) for path, data in files.items()]
    items += [_blob("app/node_modules/lib/index.js"), _blob("dist/out.js"), _blob("demo.mp4")]

    def respond(request):
        path = request.url.path.split("/", 4)[-1]
        if path == "app/test #1.tsx":
            assert str(request.url).endswith("app/test%20%231.tsx")
        return httpx.Response(200, content=files[path])

    archive, source = tmp_path / "repo.zip", tmp_path / "source"
    with _large_repo(items, respond) as client:
        assert download("a/b", archive, client) == SHA
    extract(archive, source)
    assert {
        path.relative_to(source).as_posix(): path.read_bytes()
        for path in source.rglob("*") if path.is_file()
    } == files


@pytest.mark.parametrize("item,truncated,reason", [
    (_blob("app.py"), True, "file list"),
    (dict(_blob("src/app.py"), size=repository.MAX_FILE + 1), False, "8 MiB"),
    (dict(_blob("ignored.mp3"), mode="120000"), False, "unsupported"),
    (_blob("src/../escape"), False, "unsupported"),
])
def test_refuse_incomplete_or_unsafe_tree_before_download(tmp_path, item, truncated, reason):
    with _large_repo([item], lambda _: pytest.fail("unexpected fetch"), truncated=truncated) as client:
        with pytest.raises(ScanFailure, match=reason):
            download("a/b", tmp_path / "repo.zip", client)


@pytest.mark.parametrize("response", [
    httpx.Response(200, content=b"y"), httpx.Response(200, content=b"longer"),
    httpx.Response(302, headers={"Location": "https://example.org/file"}),
])
def test_reject_modified_or_redirected_source(tmp_path, response):
    with _large_repo([_blob("app.py", b"x")], lambda _: response) as client:
        with pytest.raises(ScanFailure):
            download("a/b", tmp_path / "repo.zip", client)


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
    for limit, value, reason in (
        ("MAX_EXPANDED", 5, "100 MiB"), ("MAX_FILE", 2, "8 MiB"), ("MAX_ENTRIES", 1, "5,000"),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(repository, limit, value)
            with pytest.raises(ScanFailure, match=reason):
                extract(archive, tmp_path / limit)
