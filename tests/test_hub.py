import io
import json
import urllib.error

import pytest

from stillloads import hub
from stillloads.hub import fetch_info, fingerprint
from stillloads.models import HubInfo

A = {"rfilename": "main/test.parquet", "blobId": "p1", "lfs": {"sha256": "aaa"}}
B = {"rfilename": "data.csv", "blobId": "bbb"}
DESCRIPTION = [
    {"rfilename": name, "blobId": "x"}
    for name in ("README.md", ".gitattributes", "LICENSE.txt", "eval.yaml", "docs/info.yml", "license", "Readme.MD")
]


def test_ignores_order_and_description_files():
    assert fingerprint([A, B]) == fingerprint([B, *DESCRIPTION, A])


def test_changes_when_data_changes():
    assert fingerprint([A]) != fingerprint([{**A, "lfs": {"sha256": "zzz"}}])
    assert fingerprint([B]) != fingerprint([{**B, "blobId": "zzz"}])


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.HTTPError("url", 401, "Unauthorized", {}, None),
        urllib.error.HTTPError("url", 404, "Not Found", {}, None),
        urllib.error.HTTPError("url", 429, "Too Many Requests", {}, None),
        TimeoutError("timed out"),
        urllib.error.URLError("no network"),
    ],
)
def test_any_http_error_gives_empty_info(monkeypatch, error):
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(hub, "urlopen", fail)
    assert fetch_info("org/data") == HubInfo()


def test_short_name_gives_full_name(monkeypatch):
    asked = []

    def answer(request, timeout):
        asked.append(request.full_url)
        return io.BytesIO(json.dumps({"id": "facebook/xnli", "downloads": 260451, "siblings": [A]}).encode())

    monkeypatch.setattr(hub, "urlopen", answer)
    assert fetch_info("xnli") == HubInfo("facebook/xnli", 260451, fingerprint([A]))
    assert asked == ["https://huggingface.co/api/datasets/xnli?blobs=true"]


@pytest.mark.parametrize("answer", [b"null", b"[]", b'"text"', b"{not json"])
def test_unexpected_answer_gives_empty_info(monkeypatch, answer):
    monkeypatch.setattr(hub, "urlopen", lambda request, timeout: io.BytesIO(answer))
    assert fetch_info("org/data") == HubInfo()


def test_answer_without_a_file_list_has_no_fingerprint(monkeypatch):
    monkeypatch.setattr(hub, "urlopen", lambda request, timeout: io.BytesIO(b'{"id": "org/data", "downloads": 3}'))
    assert fetch_info("org/data") == HubInfo("org/data", 3, None)
