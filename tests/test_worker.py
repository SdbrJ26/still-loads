import json
import sys

import pytest

from stillloads.models import Attempt, LoadSpec
from stillloads.worker import describe, require_supported, run_attempt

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
    report = child(
        "import json, os; hf = {k: v for k, v in os.environ.items() if k.startswith('HF_')}; "
        "print('RESULT ' + json.dumps({'ok': False, 'error_type': 'Env', 'message': json.dumps(hf)}))"
    )
    first = json.loads(run_attempt(SPEC, command=report).message)
    second = json.loads(run_attempt(SPEC, command=report).message)
    assert "HF_TOKEN" not in first
    assert "HF_HUB_CACHE" not in first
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
