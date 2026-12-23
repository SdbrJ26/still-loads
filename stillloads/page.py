"""Builds the web page from the saved results."""

import json
import shutil
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote, urlencode

from jinja2 import Environment, PackageLoader, StrictUndefined

from stillloads.models import Alternative, LoadSpec, Row

ORDER = ("broken", "gone", "locked", "unsure", "loads")
STATIC = Path(__file__).parent / "static"


def repeat_code(spec: LoadSpec) -> str:
    """The one line of code that repeats our test."""
    parts = [json.dumps(spec.dataset, ensure_ascii=False)]
    if spec.config is not None:
        parts.append(json.dumps(spec.config, ensure_ascii=False))
    if spec.split is not None:
        parts.append(f"split={json.dumps(spec.split, ensure_ascii=False)}")
    parts += [f"{key}={json.dumps(value, ensure_ascii=False)}" for key, value in spec.options.items()]
    return f"load_dataset({', '.join(parts)}, streaming=True)"


def render(results: dict | None, fixes: dict[str, str], repo: str) -> str:
    environment = Environment(
        loader=PackageLoader("stillloads"),
        autoescape=True,  # names and errors come from strangers
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    environment.filters.update(day=_day, moment=_moment, code=repeat_code)
    rows = sorted(results["rows"], key=_position) if results else []
    return environment.get_template("page.html.j2").render(
        results=results,
        rows=rows,
        counts=[(status, sum(row.status == status for row in rows)) for status in ORDER],
        fixes=fixes,
        repo=repo,
        mistake_link=lambda row: _mistake_link(row, repo),
        dataset_link=lambda name: f"https://huggingface.co/datasets/{quote(name)}",
        alternative_note=_alternative_note,
        tested=_tested,
    )


def build(out_dir: Path, results: dict | None, fixes: dict[str, str], repo: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(render(results, fixes, repo), encoding="utf-8", newline="\n")
    for name in ("page.css", "page.js"):
        shutil.copyfile(STATIC / name, out_dir / name)


def _tested(row: Row) -> LoadSpec:
    """What we really loaded. When we pick the configuration, we read its first split."""
    if row.picked_config is None:
        return row.spec
    return replace(row.spec, config=row.picked_config, split=None)


def _position(row: Row) -> tuple:
    downloads = -1 if row.downloads is None else row.downloads
    return ORDER.index(row.status), -downloads, row.spec.dataset


def _mistake_link(row: Row, repo: str) -> str:
    says = f"{row.status.capitalize()}. {row.reason}".strip()
    body = f"The page says: {says}\n\nWhat I saw instead:\n"
    query = urlencode({"title": f"Wrong result: {row.spec.dataset}", "body": body})
    return f"https://github.com/{repo}/issues/new?{query}"


def _alternative_note(row: Row, alternative: Alternative) -> str:
    note = f"{alternative.evidence}. Loaded last night."
    if alternative.spec.dataset != row.full_name:  # the full name is the same dataset
        note += " Contents not compared with the original."
    return note


def _day(value: str) -> str:
    moment = date.fromisoformat(value[:10])
    return f"{moment.day} {moment:%B %Y}"


def _moment(value: str) -> str:
    return f"{_day(value)}, {datetime.fromisoformat(value):%H:%M} UTC"
