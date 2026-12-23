"""Commands: refresh-list, check, approve, discard, page."""

import argparse
import csv
import json
import logging
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from typing import Callable
from urllib.request import urlopen

import yaml

from stillloads.models import Alternative, LoadSpec
from stillloads.page import build
from stillloads.results import changes, is_bad_night, load, merge, put_under_review, report, save
from stillloads.runner import Pacer, run_checks
from stillloads.sources import combine, read_archive, specs_from_tasks
from stillloads.worker import require_supported

PROJECT = Path(__file__).resolve().parent.parent
DATA = PROJECT / "data"
SITE = PROJECT / "site"
TASK_ARCHIVE = "https://codeload.github.com/EleutherAI/lm-evaluation-harness/tar.gz/refs/heads/main"
FEWEST_DATASETS = 300  # fewer than this means the task files were not read properly

log = logging.getLogger("stillloads")


class LogFormatter(logging.Formatter):
    """Starts every further line with "|".

    GitHub treats a log line that starts with "::" as a command, and errors can
    contain text written by strangers.
    """

    def format(self, record: logging.LogRecord) -> str:
        return "\n| ".join(super().format(record).splitlines())


def refresh_list() -> None:
    """Rebuild the dataset list, or keep the old one if anything looks wrong."""
    try:
        specs = specs_from_tasks(download_task_files())
    except Exception as error:  # yesterday's list is better than no check at all
        log.warning("Could not read the task files, keeping the old list: %s: %s", type(error).__name__, error)
        return
    if len(specs) < FEWEST_DATASETS:
        log.warning("Found only %d datasets, keeping the old list", len(specs))
        return
    text = json.dumps([asdict(spec) for spec in specs], ensure_ascii=False, indent=1)
    (DATA / "datasets.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    log.info("The list has %d datasets", len(specs))


def download_task_files() -> dict[str, bytes]:
    with urlopen(TASK_ARCHIVE, timeout=60) as response:
        return read_archive(response)


def check(only: list[str] | None) -> None:
    library = version("datasets")
    require_supported(library)
    settings = read_settings()  # a mistake in these files must show up before the long run
    specs = combine(_task_specs(), settings.extra)
    if only:
        known = {spec.dataset: spec for spec in specs}
        specs = [known.get(name, LoadSpec(name)) for name in only]
    checks = run_checks(specs, settings.alternatives, Pacer())
    if only:
        for result in checks:
            print(result.verdict.status, result.spec.dataset, result.verdict.reason or "", sep="\t")
        return

    now = datetime.now(timezone.utc)
    today = now.date().isoformat()
    published = _published()
    previous = published["rows"] if published else []
    rows = merge(previous, checks, today)
    log.info(report(checks))
    results = {"rows": rows, "checked_at": now.isoformat(timespec="seconds"), "library": library}
    if is_bad_night(previous, checks):
        save(_held_path(), **results, held_since=None)
        _report_path().write_text(report(checks), encoding="utf-8", newline="\n")
        if published:
            save(_status_path(), **{**published, "held_since": published["held_since"] or today})
        log.warning("These results need a review. Run `approve` to publish them or `discard` to drop them.")
    else:
        _publish(results, today)


def approve() -> None:
    if not _held_path().exists():
        raise SystemExit("There is nothing waiting for approval.")
    held = load(_held_path())
    _publish(held, held["checked_at"][:10])


def discard() -> None:
    _drop_held()
    published = _published()
    if published:
        save(_status_path(), **{**published, "held_since": None})


def page() -> None:
    repo = os.environ.get("GITHUB_REPOSITORY", "OWNER/still-loads")
    settings = read_settings()
    published = _published()
    if published:
        for name in settings.overrides - {row.spec.dataset for row in published["rows"]}:
            log.warning("data/overrides.yml names %s, which is not on the page", name)
        published["rows"] = put_under_review(published["rows"], settings.overrides)
    build(SITE, published, settings.fixes, repo)


def _publish(results: dict, today: str) -> None:
    published = _published()
    _add_to_log(changes(published["rows"] if published else [], results["rows"], today))
    save(_status_path(), **{**results, "held_since": None})
    _drop_held()


def _drop_held() -> None:
    _held_path().unlink(missing_ok=True)
    _report_path().unlink(missing_ok=True)


def _add_to_log(lines: list[dict]) -> None:
    path = DATA / "changes.csv"
    is_new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, ["date", "dataset", "from", "to", "reason"], lineterminator="\n")
        if is_new:
            writer.writeheader()
        writer.writerows(lines)


def _status_path() -> Path:
    return DATA / "status.json"


def _held_path() -> Path:
    return DATA / "held.json"


def _report_path() -> Path:
    return DATA / "held.txt"


def _published() -> dict | None:
    return load(_status_path()) if _status_path().exists() else None


def _task_specs() -> list[LoadSpec]:
    path = DATA / "datasets.json"
    if not path.exists():
        raise SystemExit("There is no dataset list yet. Run `refresh-list` first.")
    return [LoadSpec(**entry) for entry in json.loads(path.read_text(encoding="utf-8"))]


@dataclass
class Settings:
    """The files in data/ that people edit by hand."""

    extra: list[LoadSpec]
    alternatives: dict[str, Alternative]
    overrides: set[str]
    fixes: dict[str, str]


def read_settings() -> Settings:
    return Settings(
        extra=_read("extra.yml", lambda content: [LoadSpec(**entry, source="extra.yml") for entry in _list(content)]),
        alternatives=_read(
            "alternatives.yml",
            lambda content: {
                entry["dataset"]: Alternative(LoadSpec(**entry["use"]), entry["evidence"]) for entry in _list(content)
            },
        ),
        overrides=_read("overrides.yml", lambda content: {_text(name) for name in _list(content)}),
        fixes=_read("fixes.yml", lambda content: {_text(k): _link(v) for k, v in _mapping(content).items()}),
    )


def _read(name: str, convert: Callable):
    try:
        return convert(yaml.safe_load((DATA / name).read_text(encoding="utf-8")))
    except Exception as error:
        raise SystemExit(f"data/{name} has a mistake: {type(error).__name__}: {error}") from error


def _list(content) -> list:
    if not isinstance(content, list | None):
        raise ValueError("every entry must start with a dash")
    return content or []


def _mapping(content) -> dict:
    if not isinstance(content, dict | None):
        raise ValueError("every line must look like `dataset: link`")
    return content or {}


def _text(value) -> str:
    if not isinstance(value, str):
        raise ValueError(f"expected plain text, found {value!r}")
    return value


def _link(value) -> str:
    if not _text(value).startswith("https://"):
        raise ValueError(f"links must start with https://, found {value!r}")
    return value


def main(arguments: list[str] | None = None) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(LogFormatter("%(asctime)s %(message)s", datefmt="%H:%M:%S"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    parser = argparse.ArgumentParser(prog="stillloads")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("refresh-list", help="rebuild the dataset list")
    check_parser = commands.add_parser("check", help="check every dataset")
    check_parser.add_argument("--only", nargs="+", metavar="NAME", help="check these and save nothing")
    commands.add_parser("approve", help="publish results that were held for review")
    commands.add_parser("discard", help="drop results that were held for review")
    commands.add_parser("page", help="build the web page")
    options = parser.parse_args(arguments)
    if options.command == "check":
        check(options.only)
    else:
        {"refresh-list": refresh_list, "approve": approve, "discard": discard, "page": page}[options.command]()


if __name__ == "__main__":
    main()
