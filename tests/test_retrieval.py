import asyncio
import json
from pathlib import Path

import httpx
import pytest

from factory.config.settings import Settings
from factory.retrieval.embedding import DIM, MODEL, Embedding, EmbeddingError, OllamaEmbedding
from factory.retrieval.source import MAX_FILE, Revision, chunk, read_file


def test_exact_lines() -> None:
    data = "α\r\nbb\nc\ndd\n".encode()
    result = chunk("docs/a.md", data, size=6, overlap=1)
    assert result == chunk("docs/a.md", data, size=6, overlap=1)
    assert [(c.start, c.end, c.ordinal) for c in result] == [(1, 2, 0), (2, 3, 1), (3, 4, 2)]
    assert result[0].text == "α\r\nbb\n"
    assert result[0].digest == chunk("a.md", result[0].text.encode())[0].digest
    assert "".join(c.text for c in chunk("a.py", data, size=6, overlap=0)) == data.decode()


@pytest.mark.parametrize(
    "path",
    [
        "/root/a.md",
        "../a.py",
        "x/../a.md",
        "x//a.md",
        "C:\\a.md",
        ".git/file.md",
        "node_modules/a.js",
        "dist/a.js",
        ".env",
        ".env.local",
        "venv/a.py",
        "a.bin",
        "secrets.md",
        "credentials.py",
        "a.min.js",
    ],
)
def test_unsafe_paths(path: str) -> None:
    with pytest.raises(ValueError):
        chunk(path, b"text")


@pytest.mark.parametrize(
    "data",
    [
        b"\0",
        b"x" * (MAX_FILE + 1),
        b"\xff",
        b"password = private",
        b'{"token":"placeholder"}',
        b"/Users/example/source",
        b"-----BEGIN PRIVATE KEY-----",
        b"x" * 1001,
    ],
)
def test_unsafe_content(data: bytes) -> None:
    with pytest.raises(ValueError):
        chunk("a.md", data)


def test_links(tmp_path: Path) -> None:
    root = tmp_path / "approved"
    root.mkdir()
    (root / "doc.md").write_bytes(b"safe")
    assert read_file(root, "doc.md") == b"safe"
    (root / "link.md").symlink_to(root / "doc.md")
    (root / "escape").symlink_to(tmp_path)
    for name in ("link.md", "escape/outside.md"):
        with pytest.raises(OSError):
            read_file(root, name)


@pytest.mark.parametrize(
    ("repo", "sha"),
    [("bad", "a" * 40), ("org/repo", "main"), ("org/../repo", "a" * 40), ("org/repo", "g" * 40)],
)
def test_identity(repo: str, sha: str) -> None:
    with pytest.raises(ValueError):
        Revision(repo, sha)


@pytest.mark.parametrize(
    "values", [(0.0,) * DIM, (1.0,) * 383, (float("nan"),) * DIM, (float("inf"),) * DIM]
)
def test_vector(values: tuple[float, ...]) -> None:
    with pytest.raises(ValueError):
        Embedding(MODEL, values)


def test_embed() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST" and request.url.path == "/api/embed"
        assert json.loads(request.content) == {"input": "sample", "model": MODEL, "truncate": False}
        assert request.extensions["timeout"]["connect"] == 2
        return httpx.Response(200, json={"model": MODEL, "embeddings": [[1.0] * DIM]})

    result = asyncio.run(OllamaEmbedding(Settings(), httpx.MockTransport(handle)).embed("sample"))
    assert result == Embedding(MODEL, (1.0,) * DIM)


@pytest.mark.parametrize(
    "reply",
    [
        httpx.ReadTimeout("private"),
        httpx.ConnectError("private"),
        httpx.Response(404),
        httpx.Response(503),
        httpx.Response(302, headers={"Location": "https://example.org"}),
        httpx.Response(200, text="private"),
        httpx.Response(200, content=b"x" * 65537),
        httpx.Response(200, json={"model": MODEL + "x", "embeddings": [[1] * DIM]}),
        *[
            httpx.Response(200, json={"model": MODEL, "embeddings": vectors})
            for vectors in ([], [[0] * DIM], [[1]], [[1] * DIM, [1] * DIM], [[True] * DIM])
        ],
    ],
)
def test_embed_failure(reply: httpx.Response | httpx.HTTPError) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if isinstance(reply, httpx.HTTPError):
            raise reply
        return reply

    with pytest.raises(EmbeddingError) as exc:
        asyncio.run(OllamaEmbedding(Settings(), httpx.MockTransport(handle)).embed("private"))
    assert "private" not in str(exc.value)
