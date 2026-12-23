"""Loads the first row of one dataset in its own process.

A separate process gives every attempt an empty cache and a time limit, and
keeps one bad dataset from stopping the whole run.

`run_attempt` is the parent side. Running this file as a module is the child.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

from stillloads.classify import classify, hit_request_limit
from stillloads.models import Attempt, LoadSpec

PROJECT = Path(__file__).resolve().parent.parent
RESULT = "RESULT "
MAX_MESSAGE = 500
MAX_MEMORY = 3 * 1024**3  # four processes run at once on a computer with 16 GB
PERMANENT = ("broken", "gone", "locked")
PRIVATE_VARIABLES = ("HF_", "HUGGING_FACE_", "GITHUB_", "ACTIONS_")


def run_attempt(spec: LoadSpec, timeout: float = 120, command: list[str] | None = None) -> Attempt:
    command = command or [sys.executable, "-m", "stillloads.worker"]
    with tempfile.TemporaryDirectory(prefix="still-loads-", ignore_cleanup_errors=True) as folder:
        # An empty folder, because the library prefers a local folder with the dataset's name.
        empty = Path(folder, "empty")
        empty.mkdir()
        try:
            done = subprocess.run(
                command,
                input=json.dumps(asdict(spec)),
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                env=_anonymous_environment(str(Path(folder, "cache"))),
                cwd=empty,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return Attempt(False, "Timeout", f"no answer after {timeout:g} seconds")
    lines = [line for line in done.stdout.splitlines() if line.startswith(RESULT)]
    if not lines:
        message = hide_local_paths(done.stderr.strip())[-MAX_MESSAGE:] or f"exit code {done.returncode}"
        return Attempt(False, "WorkerCrashed", message)
    return Attempt(**json.loads(lines[-1][len(RESULT):]))


def _anonymous_environment(cache: str) -> dict[str, str]:
    """The current environment without any settings or tokens for Hugging Face or GitHub."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(PRIVATE_VARIABLES)}
    env.update(
        HF_HOME=cache,
        HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
        HF_HUB_DISABLE_PROGRESS_BARS="1",
        HF_HUB_DISABLE_SYMLINKS_WARNING="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        PYTHONUTF8="1",
        PYTHONPATH=str(PROJECT),
    )
    return env


def limit_memory() -> None:
    """Keep one huge dataset from ending the whole run. Works on Linux, where the nightly job runs."""
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_DATA, (MAX_MEMORY, MAX_MEMORY))


def require_supported(version: str) -> None:
    """Older versions can run code that comes with a dataset, so refuse them."""
    if int(version.split(".")[0]) < 4:
        raise SystemExit(f"Still Loads needs datasets version 4 or later, found {version}.")


def describe(error: BaseException) -> Attempt:
    """Report the error, or the request limit that caused it."""
    cause: BaseException | None = error
    while cause is not None:
        attempt = Attempt(False, type(cause).__name__, hide_local_paths(str(cause))[:MAX_MESSAGE])
        if hit_request_limit(attempt):
            return attempt
        cause = cause.__cause__ or cause.__context__
    return Attempt(False, type(error).__name__, hide_local_paths(str(error))[:MAX_MESSAGE])


def hide_local_paths(text: str) -> str:
    """Errors are published, so remove folders that name the person running this."""
    for folder in (Path.cwd(), PROJECT, Path.home()):
        parts = [re.escape(part) for part in re.split(r"[\\/]+", str(folder)) if part]
        if parts:
            pattern = r"[\\/]*" + r"[\\/]+".join(parts) + r"(?![\w-])"
            text = re.sub(pattern, "~", text, flags=re.IGNORECASE)
    return text


def watch_requests(trouble: list[str]) -> None:
    """Record failed requests, because the library can hide them.

    It treats some failed requests as "this file does not exist" and then
    blames the dataset. On a request limit it sleeps for minutes, so stop there
    and let the parent wait on behalf of every dataset.
    """
    from huggingface_hub import set_client_factory
    from huggingface_hub.utils._http import default_client_factory

    def watched_client():
        client = default_client_factory()
        send = client.send

        def watched_send(request, **kwargs):
            try:
                response = send(request, **kwargs)
            except Exception as error:
                if is_trouble(request.url.host, None):
                    trouble.append(type(error).__name__)
                raise
            if response.status_code == 429:
                finish(Attempt(False, "RequestLimit", "429 Too Many Requests"))
            if is_trouble(request.url.host, response.status_code):
                trouble.append(f"HTTP {response.status_code}")
            return response

        client.send = watched_send
        return client

    set_client_factory(watched_client)


def is_trouble(host: str, status: int | None) -> bool:
    """Whether a failed request could make a healthy dataset look broken.

    `status` is None if there was no answer. The preview service does not count:
    the library works without it, and it also fails when a dataset is broken.
    """
    if host.startswith("datasets-server."):
        return False
    return status is None or status in (403, 408) or status >= 500


def settle(attempt: Attempt, trouble: list[str]) -> Attempt:
    """A permanent verdict needs a test in which every request worked."""
    if not trouble or classify(attempt).status not in PERMANENT:
        return attempt
    message = f"{trouble[0]}, then: {attempt.message}"
    return Attempt(False, "ServerTrouble", message, attempt.picked_config)


def load_first_row(spec: LoadSpec) -> Attempt:
    from datasets import get_dataset_config_names, load_dataset

    def read(config: str | None, split: str | None) -> None:
        data = load_dataset(spec.dataset, config, split=split, streaming=True, **spec.options)
        if split is None:
            data = data[next(iter(data))]
        if data.features:  # pictures and sound only have to arrive, not to be opened
            data = data.decode(False)
        next(iter(data))

    picked = None
    try:
        try:
            read(spec.config, spec.split)
        except ValueError as error:
            if spec.config is not None or "Config name is missing" not in str(error):
                raise
            picked = get_dataset_config_names(spec.dataset, revision=spec.options.get("revision"))[0]
            read(picked, None)  # the task's split may belong to another configuration
        attempt = Attempt(True)
    except Exception as error:
        attempt = describe(error)
    attempt.picked_config = picked
    return attempt


def finish(attempt: Attempt) -> None:
    print(RESULT + json.dumps(asdict(attempt)), flush=True)
    os._exit(0)  # background threads in the library can keep the process alive


def main() -> None:
    limit_memory()
    import datasets

    require_supported(datasets.__version__)
    spec = LoadSpec(**json.loads(sys.stdin.read()))
    trouble: list[str] = []
    watch_requests(trouble)
    finish(settle(load_first_row(spec), trouble))


if __name__ == "__main__":
    main()
