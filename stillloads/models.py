"""Data types shared by every part of the project."""

from dataclasses import dataclass, field
from typing import Literal

Status = Literal["loads", "broken", "gone", "locked", "unsure"]


@dataclass
class LoadSpec:
    """One dataset and the settings used to load it."""

    dataset: str
    config: str | None = None
    split: str | None = None
    options: dict = field(default_factory=dict)  # only data_files, data_dir, revision
    source: str = ""  # task file path or "extra.yml"


@dataclass
class Attempt:
    """What happened when we tried to load a dataset once."""

    ok: bool
    error_type: str | None = None
    message: str | None = None
    picked_config: str | None = None  # set when the task names no configuration


@dataclass
class Verdict:
    """An attempt translated into a status and a plain reason."""

    status: Status
    reason: str = ""


@dataclass
class HubInfo:
    """What Hugging Face says about a dataset. Empty if it did not answer."""

    full_name: str | None = None
    downloads: int | None = None
    fingerprint: str | None = None


@dataclass
class Alternative:
    """Another way to load the same benchmark, and why we suggest it."""

    spec: LoadSpec
    evidence: str


@dataclass
class Check:
    """Tonight's result for one dataset."""

    spec: LoadSpec
    verdict: Verdict
    error: str | None = None
    info: HubInfo = field(default_factory=HubInfo)
    alternative: Alternative | None = None  # set only if it loaded tonight
    picked_config: str | None = None


@dataclass
class Row:
    """One line on the page. Dates are YYYY-MM-DD."""

    spec: LoadSpec
    status: Status
    reason: str
    error: str | None
    since: str  # when the current status began
    last_confirmed: str | None  # last night with a clear answer
    full_name: str | None
    downloads: int | None
    fingerprint: str | None
    data_changed_on: str | None
    alternative: Alternative | None
    picked_config: str | None
