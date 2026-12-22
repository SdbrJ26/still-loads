"""Commands: refresh-list, check, approve, discard, page."""

import argparse
import csv
import json
import logging
import os
import tarfile
from dataclasses import asdict
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from urllib.request import urlopen

import yaml

from stillloads.models import Alternative, LoadSpec
from stillloads.page import build
from stillloads.results import changes, is_bad_night, load, merge, save
from stillloads.runner import Pacer, run_checks
from stillloads.sources import combine, read_archive, specs_from_tasks
from stillloads.worker import require_supported

PROJECT = Path(__file__).resolve().parent.parent
DATA = PROJECT / "data"
SITE = PROJECT / "site"
TASK_ARCHIVE = "https://codeload.github.com/EleutherAI/lm-evaluation-harness/tar.gz/refs/heads/main"
FEWEST_DATASETS = 300  # fewer than this means the task files were not read properly

log = logging.getLogger("stillloads")


def refresh_list() -> None:
    """Rebuild the dataset list, or keep the old one if anything looks wrong."""
    try:
        specs = specs_from_tasks(download_task_files())
    except (OSError, EOFError, tarfile.TarError) as error:
        log.warning("Could not download the task files, keeping the old list: %s", error)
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
    specs = _all_specs()
    if only:
        known = {spec.dataset: spec for spec in specs}
        specs = [known.get(name, LoadSpec(name)) for name in only]
    checks = run_checks(specs, _alternatives(), Pacer())
    if only:
        for result in checks:
            print(result.verdict.status, result.spec.dataset, result.verdict.reason or "", sep="\t")
        return

    now = datetime.now(timezone.utc)
    today = now.date().isoformat()
    published = _published()
    previous = published["rows"] if published else []
    rows = merge(previous, checks, set(_read_yaml("overrides.yml")), today)
    results = {"rows": rows, "checked_at": now.isoformat(timespec="seconds"), "library": library}
    if is_bad_night(previous, checks):
        save(_held_path(), **results, held_since=None)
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
    _held_path().unlink(missing_ok=True)
    published = _published()
    if published:
        save(_status_path(), **{**published, "held_since": None})


def page() -> None:
    repo = os.environ.get("GITHUB_REPOSITORY", "OWNER/still-loads")
    build(SITE, _published(), _read_yaml("fixes.yml"), repo)


def _publish(results: dict, today: str) -> None:
    published = _published()
    _add_to_log(changes(published["rows"] if published else [], results["rows"], today))
    save(_status_path(), **{**results, "held_since": None})
    _held_path().unlink(missing_ok=True)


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


def _published() -> dict | None:
    return load(_status_path()) if _status_path().exists() else None


def _all_specs() -> list[LoadSpec]:
    path = DATA / "datasets.json"
    if not path.exists():
        raise SystemExit("There is no dataset list yet. Run `refresh-list` first.")
    from_tasks = [LoadSpec(**entry) for entry in json.loads(path.read_text(encoding="utf-8"))]
    extra = [LoadSpec(**entry, source="extra.yml") for entry in _read_yaml("extra.yml")]
    return combine(from_tasks, extra)


def _alternatives() -> dict[str, Alternative]:
    return {
        entry["dataset"]: Alternative(LoadSpec(**entry["use"]), entry["evidence"])
        for entry in _read_yaml("alternatives.yml")
    }


def _read_yaml(name: str):
    return yaml.safe_load((DATA / name).read_text(encoding="utf-8"))


def main(arguments: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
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
