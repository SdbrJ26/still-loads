"""Builds the list of datasets from lm-evaluation-harness task files."""

import logging
import posixpath
import re
import tarfile
from typing import BinaryIO

import yaml

from stillloads.models import LoadSpec

TASKS = "lm_eval/tasks/"
LOCAL_FILE_LOADERS = {"json", "csv", "parquet", "text", "arrow"}
FILE_SETTINGS = ("data_files", "data_dir", "revision")
MAX_SETTINGS = 1000  # values in one task's load settings; the largest real one has far fewer

# `name` or `owner/name`. Anything else, such as a folder path, would make the
# library load files from the computer that runs the check.
HUB_NAME = re.compile(r"[A-Za-z0-9_][\w.-]*(/[A-Za-z0-9_][\w.-]*)?", re.ASCII)

log = logging.getLogger(__name__)


class _TaskLoader(yaml.SafeLoader):
    """Safe YAML that reads custom tags such as `!function` as nothing."""


_TaskLoader.add_multi_constructor("!", lambda loader, suffix, node: None)


def read_archive(stream: BinaryIO) -> dict[str, bytes]:
    files = {}
    with tarfile.open(fileobj=stream, mode="r|gz") as archive:
        for member in archive:
            path = member.name.split("/", 1)[-1]
            if member.isfile() and path.startswith(TASKS):
                files[path] = archive.extractfile(member).read()
    return files


def specs_from_tasks(files: dict[str, bytes]) -> list[LoadSpec]:
    """One spec per dataset, using the first task that names a configuration."""
    chosen: dict[str, LoadSpec] = {}
    parsed: dict[str, dict] = {}
    for path in sorted(files):
        if not path.endswith((".yaml", ".yml")):
            continue
        try:
            spec = _spec(_with_includes(path, files, parsed), path)
        except Exception as error:  # other people's files: skip what we cannot read
            log.warning("Skipped %s: %s: %s", path, type(error).__name__, error)
            continue
        if spec is None:
            continue
        current = chosen.get(spec.dataset)
        if current is None or (current.config is None and spec.config is not None):
            chosen[spec.dataset] = spec
    return [chosen[name] for name in sorted(chosen)]


def combine(task_specs: list[LoadSpec], extra: list[LoadSpec]) -> list[LoadSpec]:
    by_name = {spec.dataset: spec for spec in [*task_specs, *extra]}
    return [by_name[name] for name in sorted(by_name)]


def _spec(task: dict, path: str) -> LoadSpec | None:
    dataset = task.get("dataset_path")
    if not isinstance(task.get("task"), str) or not isinstance(dataset, str):
        return None
    if not HUB_NAME.fullmatch(dataset) or dataset in LOCAL_FILE_LOADERS:
        return None
    config = task.get("dataset_name")
    split = task.get("test_split") or task.get("validation_split") or task.get("training_split")
    if not isinstance(config, str | None) or not isinstance(split, str | None):
        return None
    settings = task.get("dataset_kwargs") or {}
    options = {key: settings[key] for key in FILE_SETTINGS if key in settings}
    if _is_huge(options):
        raise ValueError("the load settings are too large")
    return LoadSpec(
        dataset=dataset,
        config=config,
        split=split,
        options=options,
        source=path,
    )


def _is_huge(value) -> bool:
    """Count values, but stop early: YAML can repeat a small list billions of times."""
    waiting, count = [value], 0
    while waiting:
        item = waiting.pop()
        count += 1
        if count > MAX_SETTINGS:
            return True
        if isinstance(item, dict):
            waiting.extend(item.values())
        elif isinstance(item, list):
            waiting.extend(item)
    return False


def _with_includes(path: str, files: dict[str, bytes], parsed: dict[str, dict], seen: tuple = ()) -> dict:
    """The file's values on top of those of the files it includes."""
    if path in seen or path not in files:
        return {}
    if path not in parsed:
        parsed[path] = _parse(files[path])
    own = parsed[path]
    includes = own.get("include") or []
    merged: dict = {}
    for include in [includes] if isinstance(includes, str) else includes:
        target = posixpath.normpath(posixpath.join(posixpath.dirname(path), str(include)))
        merged.update(_with_includes(target, files, parsed, (*seen, path)))
    merged.update({key: value for key, value in own.items() if key != "include"})
    return merged


def _parse(content: bytes) -> dict:
    value = yaml.load(content, Loader=_TaskLoader)
    return value if isinstance(value, dict) else {}
