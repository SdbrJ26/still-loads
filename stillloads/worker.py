"""Loads the first row of one dataset in its own process.

A separate process gives every attempt an empty cache and a time limit, and
keeps one bad dataset from stopping the whole run.

`run_attempt` is the parent side. Running this file as a module is the child.
"""

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

from stillloads.classify import hit_request_limit
from stillloads.models import Attempt, LoadSpec

PROJECT = Path(__file__).resolve().parent.parent
RESULT = "RESULT "
MAX_MESSAGE = 500


def run_attempt(spec: LoadSpec, timeout: float = 120, command: list[str] | None = None) -> Attempt:
    command = command or [sys.executable, "-m", "stillloads.worker"]
    with tempfile.TemporaryDirectory(prefix="still-loads-", ignore_cleanup_errors=True) as cache:
        try:
            done = subprocess.run(
                command,
                input=json.dumps(asdict(spec)),
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                env=_anonymous_environment(cache),
                cwd=PROJECT,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return Attempt(False, "Timeout", f"no answer after {timeout:g} seconds")
    lines = [line for line in done.stdout.splitlines() if line.startswith(RESULT)]
    if not lines:
        return Attempt(False, "WorkerCrashed", done.stderr.strip()[-MAX_MESSAGE:] or f"exit code {done.returncode}")
    return Attempt(**json.loads(lines[-1][len(RESULT):]))


def _anonymous_environment(cache: str) -> dict[str, str]:
    """The current environment without any Hugging Face settings or tokens."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("HF_", "HUGGING_FACE_"))}
    env.update(
        HF_HOME=cache,
        HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
        HF_HUB_DISABLE_PROGRESS_BARS="1",
        HF_HUB_DISABLE_SYMLINKS_WARNING="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        PYTHONUTF8="1",
    )
    return env


def require_supported(version: str) -> None:
    """Older versions can run code that comes with a dataset, so refuse them."""
    if int(version.split(".")[0]) < 4:
        raise SystemExit(f"Still Loads needs datasets version 4 or later, found {version}.")


def describe(error: BaseException) -> Attempt:
    """Report the error, or the request limit that caused it."""
    cause: BaseException | None = error
    while cause is not None:
        attempt = Attempt(False, type(cause).__name__, str(cause)[:MAX_MESSAGE])
        if hit_request_limit(attempt):
            return attempt
        cause = cause.__cause__ or cause.__context__
    return Attempt(False, type(error).__name__, str(error)[:MAX_MESSAGE])


def load_first_row(spec: LoadSpec) -> None:
    from datasets import get_dataset_config_names, load_dataset

    def read(config: str | None) -> None:
        data = load_dataset(spec.dataset, config, split=spec.split, streaming=True, **spec.options)
        if spec.split is None:
            data = data[next(iter(data))]
        next(iter(data))

    try:
        read(spec.config)
    except ValueError as error:
        if spec.config is not None or "Config name is missing" not in str(error):
            raise
        read(get_dataset_config_names(spec.dataset)[0])


def main() -> None:
    import datasets

    require_supported(datasets.__version__)
    spec = LoadSpec(**json.loads(sys.stdin.read()))
    try:
        load_first_row(spec)
        attempt = Attempt(True)
    except Exception as error:
        attempt = describe(error)
    print(RESULT + json.dumps(asdict(attempt)), flush=True)
    os._exit(0)  # background threads in the library can keep the process alive


if __name__ == "__main__":
    main()
