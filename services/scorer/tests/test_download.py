"""Verify download integrity and cleanup using an in-memory response, not weights."""

import hashlib
import io
from pathlib import Path
from typing import Any

import pytest

from src import download_model


class Response(io.BytesIO):
    url = "https://example.com/fixture.gguf"


@pytest.mark.parametrize("failure", [None, "checksum", "size", "redirect"])
def test_verified_download_and_failed_partial_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str | None
) -> None:
    payload = b"GGUFfixture-only"
    expected = hashlib.sha256(payload).hexdigest()
    target = tmp_path / "scorer.gguf"

    def open_url(*args: Any, **kwargs: Any) -> Response:
        response = Response(payload)
        if failure == "redirect":
            response.url = "http://example.com/fixture.gguf"
        return response

    monkeypatch.setattr(download_model.urllib.request, "urlopen", open_url)
    if failure:
        with pytest.raises(ValueError):
            download_model.download(
                Response.url,
                "0" * 64 if failure == "checksum" else expected,
                target,
                max_bytes=4 if failure == "size" else 1000,
            )
        assert not target.exists()
    else:
        download_model.download(Response.url, expected, target)
        assert target.read_bytes() == payload
        download_model.download(Response.url, expected, target)
        target.write_bytes(b"GGUFcorrupt")
        with pytest.raises(ValueError, match="overwrite"):
            download_model.download(Response.url, expected, target)
    assert not list(tmp_path.glob("*.part"))
