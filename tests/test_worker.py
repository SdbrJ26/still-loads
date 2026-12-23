import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from stillloads.models import Attempt, LoadSpec
from stillloads.worker import describe, hide_local_paths, is_trouble, require_supported, run_attempt, settle

SPEC = LoadSpec("org/data")


def child(code):
    return [sys.executable, "-c", code]


def test_reads_last_result_line():
    noisy = child("""print('RESULT is not json'); print('progress 50%'); print('RESULT {"ok": true}')""")
    assert run_attempt(SPEC, command=noisy) == Attempt(True)


def test_hang_becomes_timeout():
    attempt = run_attempt(SPEC, timeout=1, command=child("import time; time.sleep(30)"))
    assert (attempt.ok, attempt.error_type) == (False, "Timeout")


def test_crash_becomes_error():
    attempt = run_attempt(SPEC, command=child("import sys; sys.stderr.write('out of memory'); sys.exit(3)"))
    assert (attempt.ok, attempt.error_type) == (False, "WorkerCrashed")
    assert "out of memory" in attempt.message


def test_each_attempt_is_anonymous_with_new_cache(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "secret")
    monkeypatch.setenv("HF_HUB_CACHE", "/shared/cache")
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "secret")
    report = child(
        "import json, os; hf = {k: v for k, v in os.environ.items() if k.startswith(('HF_', 'GITHUB_', 'ACTIONS_'))}; "
        "print('RESULT ' + json.dumps({'ok': False, 'error_type': 'Env', 'message': json.dumps(hf)}))"
    )
    first = json.loads(run_attempt(SPEC, command=report).message)
    second = json.loads(run_attempt(SPEC, command=report).message)
    assert "HF_TOKEN" not in first
    assert "HF_HUB_CACHE" not in first
    assert not [name for name in first if name.startswith(("GITHUB_", "ACTIONS_"))]
    assert first["HF_HUB_DISABLE_IMPLICIT_TOKEN"] == "1"
    assert first["HF_HOME"] != second["HF_HOME"]


def test_request_limit_hidden_behind_another_error_is_reported():
    try:
        try:
            raise OSError("429 Too Many Requests")
        except OSError as limit:
            raise FileNotFoundError("No (supported) data files found in org/data") from limit
    except FileNotFoundError as error:
        attempt = describe(error)
    assert attempt == Attempt(False, "OSError", "429 Too Many Requests")


def test_old_library_is_refused():
    require_supported("5.2.0")
    with pytest.raises(SystemExit, match="version 4"):
        require_supported("3.6.0")


@pytest.fixture
def two_configs(tmp_path):
    """A healthy dataset: configuration "a" has only train, "b" has only test."""
    (tmp_path / "a.jsonl").write_text('{"x": 1}\n')
    (tmp_path / "b.jsonl").write_text('{"x": 2}\n')
    (tmp_path / "README.md").write_text(
        "---\nconfigs:\n"
        "- config_name: a\n  data_files:\n  - {split: train, path: a.jsonl}\n"
        "- config_name: b\n  data_files:\n  - {split: test, path: b.jsonl}\n---\n"
    )
    return str(tmp_path)


def test_split_missing_from_a_config_we_picked_is_not_a_failure(two_configs):
    assert run_attempt(LoadSpec(two_configs, split="test")) == Attempt(True, picked_config="a")


def test_split_missing_from_a_named_config_is_a_failure(two_configs):
    attempt = run_attempt(LoadSpec(two_configs, "a", "test"))
    assert (attempt.ok, attempt.picked_config) == (False, None)
    assert "Bad split: test" in attempt.message


def test_request_limit_is_reported_at_once():
    """The library would sleep for 250 seconds here, and the attempt would time out."""

    class Refuse(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(429)
            self.send_header("RateLimit", '"api";r=0;t=250')
            self.end_headers()

        do_HEAD = do_GET

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Refuse)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    command = child(
        f"import os; os.environ['HF_ENDPOINT'] = 'http://127.0.0.1:{server.server_port}'; "
        "from stillloads.worker import main; main()"
    )
    try:
        attempt = run_attempt(SPEC, timeout=60, command=command)
    finally:
        server.shutdown()
    assert attempt == Attempt(False, "RequestLimit", "429 Too Many Requests")


@pytest.mark.parametrize(
    "host,status,expected",
    [
        ("huggingface.co", 200, False),
        ("huggingface.co", 401, False),  # the real answer for a deleted dataset
        ("huggingface.co", 404, False),  # the real answer for a missing file
        ("huggingface.co", 403, True),
        ("huggingface.co", 503, True),
        ("huggingface.co", None, True),  # no connection
        ("cdn.example.org", 500, True),
        # The preview service is optional: the library carries on without it.
        ("datasets-server.huggingface.co", 501, False),
        ("datasets-server.huggingface.co", None, False),
    ],
)
def test_which_failed_requests_count(host, status, expected):
    assert is_trouble(host, status) == expected


def test_server_trouble_prevents_a_permanent_verdict():
    missing = Attempt(False, "ValueError", "BuilderConfig 'main' not found. Available: ['default']")
    assert settle(missing, []) == missing
    settled = settle(missing, ["HTTP 503"])
    assert settled.error_type == "ServerTrouble"
    assert settled.message == "HTTP 503, then: " + missing.message
    assert settle(Attempt(True), ["HTTP 503"]) == Attempt(True)  # it loaded after a retry
    crash = Attempt(False, "KeyError", "'x'")
    assert settle(crash, ["HTTP 503"]) == crash  # already unsure, keep the real error


def test_local_paths_are_hidden():
    home = str(Path.home())
    for spelling in (home, home.replace("\\", "/"), home.replace("\\", "\\\\"), home.upper()):
        shown = hide_local_paths(f"No file at {spelling}/cache/data.csv")
        assert Path.home().name.lower() not in shown.lower()
        assert shown.endswith("/cache/data.csv")


def test_images_are_read_but_not_decoded(tmp_path):
    """Decoding needs an extra library, and would open pictures made by strangers."""
    (tmp_path / "data.jsonl").write_text('{"image": {"bytes": null, "path": "a.png"}}\n')
    (tmp_path / "README.md").write_text(
        "---\ndataset_info:\n  features:\n  - {name: image, dtype: image}\n  splits:\n  - {name: train}\n---\n"
    )
    assert run_attempt(LoadSpec(str(tmp_path))) == Attempt(True)


def test_child_runs_in_an_empty_folder():
    """Otherwise a dataset called "docs" would load our own docs folder."""
    look = child(
        "import json, os; "
        "print('RESULT ' + json.dumps({'ok': False, 'error_type': 'Look', 'message': json.dumps(os.listdir('.'))}))"
    )
    assert json.loads(run_attempt(SPEC, command=look).message) == []


@pytest.mark.skipif(sys.platform != "linux", reason="the limit uses a Linux feature")
def test_memory_is_limited():
    greedy = child(
        "from stillloads.worker import finish, limit_memory; from stillloads.models import Attempt; limit_memory()\n"
        "try: bytearray(4 * 1024**3); finish(Attempt(True))\n"
        "except MemoryError: finish(Attempt(False, 'MemoryError', ''))"
    )
    assert run_attempt(SPEC, command=greedy).error_type == "MemoryError"
