import csv
import http.client
import json
import logging

import pytest

from stillloads import cli
from stillloads.models import Check, HubInfo, LoadSpec, Verdict
from stillloads.results import load

LOADS, BROKEN = Verdict("loads"), Verdict("broken", "Its data files are missing")
NAMES = [f"org/{n}" for n in range(20)]


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A temporary data folder where every dataset loads unless told otherwise."""
    data = tmp_path / "data"
    data.mkdir()
    for name, content in {"extra": "[]", "alternatives": "[]", "overrides": "[]", "fixes": "{}"}.items():
        (data / f"{name}.yml").write_text(content)
    (data / "datasets.json").write_text(json.dumps([{"dataset": name} for name in NAMES]))
    monkeypatch.setattr(cli, "DATA", data)
    monkeypatch.setattr(cli, "SITE", tmp_path / "site")
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/still-loads")
    return data


def tonight(monkeypatch, broken=()):
    def fake(specs, alternatives, pacer):
        return [Check(s, BROKEN if s.dataset in broken else LOADS, None, HubInfo(s.dataset, 1, "f")) for s in specs]

    monkeypatch.setattr(cli, "run_checks", fake)


def statuses(path):
    return {row.spec.dataset: row.status for row in load(path)["rows"]}


def log_lines(project):
    with open(project / "changes.csv", encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@pytest.fixture
def approved(project, monkeypatch):
    """A project whose first results were approved."""
    tonight(monkeypatch)
    cli.main(["check"])
    cli.main(["approve"])
    return project


def test_first_run_is_held_until_approved(project, monkeypatch):
    tonight(monkeypatch)
    cli.main(["check"])
    assert (project / "held.json").exists()
    assert not (project / "status.json").exists()
    cli.main(["approve"])
    assert statuses(project / "status.json") == dict.fromkeys(NAMES, "loads")
    assert not (project / "held.json").exists()
    assert len(log_lines(project)) == 20


def test_good_night_updates_status_and_log(approved, monkeypatch):
    tonight(monkeypatch, broken=["org/3"])
    cli.main(["check"])
    assert statuses(approved / "status.json")["org/3"] == "broken"
    assert len(log_lines(approved)) == 21
    assert (log_lines(approved)[-1]["dataset"], log_lines(approved)[-1]["to"]) == ("org/3", "broken")


def test_bad_night_keeps_rows_and_sets_held_since(approved, monkeypatch):
    before = load(approved / "status.json")
    tonight(monkeypatch, broken=["org/3", "org/4"])
    cli.main(["check"])
    after = load(approved / "status.json")
    assert after["rows"] == before["rows"]
    assert after["checked_at"] == before["checked_at"]
    assert after["held_since"]
    assert statuses(approved / "held.json")["org/3"] == "broken"
    assert len(log_lines(approved)) == 20


def test_good_night_after_a_bad_one_clears_the_warning(approved, monkeypatch):
    tonight(monkeypatch, broken=NAMES)
    cli.main(["check"])
    tonight(monkeypatch)
    cli.main(["check"])
    assert load(approved / "status.json")["held_since"] is None
    assert not (approved / "held.json").exists()


def test_approve_after_a_bad_night_publishes_it(approved, monkeypatch):
    tonight(monkeypatch, broken=["org/3", "org/4"])
    cli.main(["check"])
    cli.main(["approve"])
    assert statuses(approved / "status.json")["org/4"] == "broken"
    assert load(approved / "status.json")["held_since"] is None


def test_discard_removes_held_results(approved, monkeypatch):
    tonight(monkeypatch, broken=NAMES)
    cli.main(["check"])
    cli.main(["discard"])
    assert not (approved / "held.json").exists()
    assert load(approved / "status.json")["held_since"] is None
    assert statuses(approved / "status.json")["org/3"] == "loads"


def test_approve_with_nothing_held_explains_itself(approved):
    with pytest.raises(SystemExit, match="nothing waiting"):
        cli.main(["approve"])


@pytest.mark.parametrize("download", [OSError("no network"), http.client.IncompleteRead(b""), RecursionError(), {}])
def test_failed_list_download_keeps_old_list(project, monkeypatch, download, caplog):
    def fake():
        if isinstance(download, Exception):
            raise download
        return download

    monkeypatch.setattr(cli, "download_task_files", fake)
    before = (project / "datasets.json").read_text()
    cli.main(["refresh-list"])
    assert (project / "datasets.json").read_text() == before
    assert "keeping the old list" in caplog.text


def test_refresh_list_saves_what_it_found(project, monkeypatch):
    files = {
        f"lm_eval/tasks/{n}.yaml": f"task: t{n}\ndataset_path: org/d{n}\ntest_split: test\n".encode()
        for n in range(300)
    }
    monkeypatch.setattr(cli, "download_task_files", lambda: files)
    cli.main(["refresh-list"])
    saved = json.loads((project / "datasets.json").read_text())
    assert len(saved) == 300
    assert LoadSpec(**saved[0]) == LoadSpec("org/d0", None, "test", {}, "lm_eval/tasks/0.yaml")


def test_only_writes_nothing(project, monkeypatch, capsys):
    tonight(monkeypatch, broken=["org/3"])
    cli.main(["check", "--only", "org/3", "org/new"])
    assert sorted(path.name for path in project.iterdir()) == [
        "alternatives.yml", "datasets.json", "extra.yml", "fixes.yml", "overrides.yml",
    ]
    output = capsys.readouterr().out
    assert "broken" in output and "org/3" in output
    assert "org/new" in output


def test_hand_picked_files_are_used(project, monkeypatch):
    (project / "extra.yml").write_text("- {dataset: org/extra, config: en}")
    (project / "alternatives.yml").write_text("- {dataset: org/1, use: {dataset: org/copy}, evidence: Because}")
    (project / "overrides.yml").write_text("- org/2")
    seen = {}

    def fake(specs, alternatives, pacer):
        seen.update(specs=specs, alternatives=alternatives)
        return [Check(spec, LOADS) for spec in specs]

    monkeypatch.setattr(cli, "run_checks", fake)
    cli.main(["check"])
    assert LoadSpec("org/extra", "en", source="extra.yml") in seen["specs"]
    assert seen["alternatives"]["org/1"].spec == LoadSpec("org/copy")


def test_override_added_during_review_reaches_the_page(project, monkeypatch):
    tonight(monkeypatch, broken=["org/3", "org/4"])
    cli.main(["check"])
    (project / "overrides.yml").write_text("- org/3")
    cli.main(["approve"])
    cli.main(["page"])
    html = (cli.SITE / "index.html").read_text(encoding="utf-8")
    assert 'data-name="org/3" data-status="unsure"' in html
    assert 'data-name="org/4" data-status="broken"' in html


def test_override_without_a_match_is_reported(approved, caplog):
    (approved / "overrides.yml").write_text("- org/typo")
    cli.main(["page"])
    assert "org/typo" in caplog.text


@pytest.mark.parametrize("name", ["extra", "alternatives", "overrides", "fixes"])
def test_file_with_only_comments_counts_as_empty(project, monkeypatch, name):
    (project / f"{name}.yml").write_text("# nothing here\n")
    tonight(monkeypatch)
    cli.main(["check"])
    cli.main(["page"])


@pytest.mark.parametrize(
    "name,content",
    [
        ("overrides", "org/3"),
        ("overrides", "- {dataset: org/3}"),
        ("overrides", "- [unclosed"),
        ("fixes", "- org/3"),
        ("fixes", "org/3: javascript:alert(1)"),
        ("fixes", "org/3: http://example.org"),
        ("extra", "- org/3"),
        ("extra", "- {config: en}"),
        ("alternatives", "- {dataset: org/3}"),
    ],
)
def test_wrong_file_is_rejected_before_the_check(project, monkeypatch, name, content):
    (project / f"{name}.yml").write_text(content)
    monkeypatch.setattr(cli, "run_checks", lambda *args: pytest.fail("the check should not start"))
    with pytest.raises(SystemExit, match=f"{name}.yml"):
        cli.main(["check"])


def test_real_hand_edited_files_are_valid():
    cli.read_settings()


def test_held_report_explains_the_night(approved, monkeypatch):
    tonight(monkeypatch, broken=["org/3", "org/4"])
    cli.main(["check"])
    assert "org/4" in (approved / "held.txt").read_text(encoding="utf-8")
    cli.main(["discard"])
    assert not (approved / "held.txt").exists()


def test_page_before_and_after_first_results(project, monkeypatch):
    cli.main(["page"])
    assert "waiting for review" in (cli.SITE / "index.html").read_text(encoding="utf-8")
    tonight(monkeypatch)
    cli.main(["check"])
    cli.main(["approve"])
    cli.main(["page"])
    assert "org/3" in (cli.SITE / "index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("newline", ["\n", "\r", "\r\n", "\u2028"])
def test_log_lines_cannot_look_like_github_commands(newline):
    """GitHub runs log lines that start with "::", even after spaces."""
    text = f"bad settings{newline}  ::stop-commands::x{newline}::error::Hacked"
    record = logging.LogRecord("stillloads", logging.INFO, "", 0, "%s", (text,), None)
    lines = cli.LogFormatter("%(message)s").format(record).splitlines()
    assert len(lines) == 3
    assert not [line for line in lines if line.lstrip().startswith("::")]
