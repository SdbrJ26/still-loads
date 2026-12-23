"""Combines tonight's checks with yesterday's page, and saves the result."""

import json
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path
from typing import get_args

from stillloads.models import Alternative, Check, LoadSpec, Row, Status

BAD_NIGHT_PERCENT = 5


def merge(previous: list[Row], checks: list[Check], today: str) -> list[Row]:
    old_rows = {row.spec.dataset: row for row in previous}
    rows = []
    for check in checks:
        old = old_rows.get(check.spec.dataset)
        if old and not _same_settings(old.spec, check.spec):
            old = None  # a different question, so earlier answers do not apply
        rows.append(_row(old, check, today))
    return rows


def put_under_review(rows: list[Row], names: set[str]) -> list[Row]:
    """Take back the claim about datasets with a reported mistake.

    This happens when the page is built, so it applies at once to any results,
    and the saved results keep what the check really found.
    """
    return [
        replace(row, status="unsure", reason="Under review after a report", error=None, alternative=None)
        if row.spec.dataset in names
        else row
        for row in rows
    ]


def report(checks: list[Check]) -> str:
    """Tonight's raw results in plain text, for the person who reviews them."""
    counts = Counter(check.verdict.status for check in checks)
    lines = ["Tonight: " + ", ".join(f"{counts[status]} {status}" for status in get_args(Status) if counts[status])]
    for check in sorted(checks, key=lambda check: (check.verdict.status, check.spec.dataset)):
        if check.verdict.status != "loads":
            lines += ["", f"{check.verdict.status}: {check.spec.dataset}", f"  {check.verdict.reason}", f"  {check.error}"]
    return "\n".join(lines) + "\n"


def is_bad_night(previous: list[Row], checks: list[Check]) -> bool:
    """True if so many datasets stopped loading that the check itself is suspect."""
    if not previous:
        return True  # the first results always need a review
    loaded = {row.spec.dataset for row in previous if row.status == "loads"}
    tonight = [check.verdict.status for check in checks if check.spec.dataset in loaded]
    not_loading = sum(status != "loads" for status in tonight)
    return not_loading * 100 > len(tonight) * BAD_NIGHT_PERCENT


def changes(previous: list[Row], current: list[Row], today: str) -> list[dict]:
    old_status = {row.spec.dataset: row.status for row in previous}
    return [
        {
            "date": today,
            "dataset": row.spec.dataset,
            "from": old_status.get(row.spec.dataset, ""),
            "to": row.status,
            "reason": row.reason,
        }
        for row in current
        if old_status.get(row.spec.dataset) != row.status
    ]


def save(path: Path, rows: list[Row], checked_at: str, library: str, held_since: str | None) -> None:
    content = {
        "checked_at": checked_at,
        "library": library,
        "held_since": held_since,
        "rows": [asdict(row) for row in rows],
    }
    text = json.dumps(content, ensure_ascii=False, indent=1)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def load(path: Path) -> dict:
    content = json.loads(path.read_text(encoding="utf-8"))
    content["rows"] = [_read_row(row) for row in content["rows"]]
    return content


def _row(old: Row | None, check: Check, today: str) -> Row:
    status, reason, error = check.verdict.status, check.verdict.reason, check.error
    last_confirmed: str | None = today
    picked_config = check.picked_config
    if status == "unsure":
        last_confirmed = old.last_confirmed if old else None
        if old and old.status != "unsure":
            picked_config = old.picked_config
            status, reason, error = old.status, old.reason, old.error

    fingerprint = check.info.fingerprint or (old.fingerprint if old else None)
    changed_on = old.data_changed_on if old else None
    if old and old.fingerprint and fingerprint != old.fingerprint:
        changed_on = today
    downloads = check.info.downloads
    if downloads is None and old:
        downloads = old.downloads
    return Row(
        spec=check.spec,
        status=status,
        reason=reason,
        error=error,
        since=old.since if old and old.status == status else today,
        last_confirmed=last_confirmed,
        full_name=check.info.full_name or (old.full_name if old else None),
        downloads=downloads,
        fingerprint=fingerprint,
        data_changed_on=changed_on,
        alternative=check.alternative,
        picked_config=picked_config,
    )


def _same_settings(a: LoadSpec, b: LoadSpec) -> bool:
    return replace(a, source="") == replace(b, source="")


def _read_row(row: dict) -> Row:
    alternative = row["alternative"]
    if alternative:
        alternative = Alternative(LoadSpec(**alternative["spec"]), alternative["evidence"])
    return Row(**{**row, "spec": LoadSpec(**row["spec"]), "alternative": alternative})
