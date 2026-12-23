from dataclasses import replace

from stillloads.models import Alternative, Check, HubInfo, LoadSpec, Row, Verdict
from stillloads.results import changes, is_bad_night, load, merge, put_under_review, report, save

YESTERDAY, TODAY = "2026-12-23", "2026-12-24"
LOADS = Verdict("loads")
BROKEN = Verdict("broken", "Its data files are missing")
UNSURE = Verdict("unsure", "Took too long to answer")


def check(name="org/d", verdict=LOADS, error=None, info=HubInfo("org/d", 10, "f1"), alternative=None):
    return Check(LoadSpec(name), verdict, error, info, alternative)


def yesterday(*checks):
    return merge([], list(checks), YESTERDAY)


def tonight(previous, *checks):
    return merge(previous, list(checks), TODAY)


def test_new_dataset_gets_a_full_row():
    copy = Alternative(LoadSpec("org/copy"), "Used by someone")
    [row] = yesterday(check(verdict=BROKEN, error="no files", alternative=copy))
    assert row == Row(
        spec=LoadSpec("org/d"), status="broken", reason=BROKEN.reason, error="no files",
        since=YESTERDAY, last_confirmed=YESTERDAY, full_name="org/d", downloads=10,
        fingerprint="f1", data_changed_on=None, alternative=copy, picked_config=None,
    )


def test_unsure_keeps_last_confirmed_status():
    [row] = tonight(yesterday(check(verdict=BROKEN, error="no files")), check(verdict=UNSURE, error="slow"))
    assert (row.status, row.reason, row.error) == ("broken", BROKEN.reason, "no files")
    assert row.last_confirmed == YESTERDAY


def test_unsure_with_no_history_is_unsure():
    [row] = yesterday(check(verdict=UNSURE))
    assert (row.status, row.last_confirmed) == ("unsure", None)


def test_since_moves_only_when_status_changes():
    before = yesterday(check())
    assert tonight(before, check())[0].since == YESTERDAY
    assert tonight(before, check(verdict=BROKEN))[0].since == TODAY


def test_data_change_is_marked_and_remembered():
    [row] = tonight(yesterday(check()), check(info=HubInfo("org/d", 10, "f2")))
    assert (row.fingerprint, row.data_changed_on) == ("f2", TODAY)
    [later] = merge([row], [check(info=HubInfo("org/d", 10, "f2"))], "2026-12-25")
    assert later.data_changed_on == TODAY


def test_missing_details_keep_the_old_ones():
    [row] = tonight(yesterday(check()), check(info=HubInfo()))
    assert (row.fingerprint, row.data_changed_on, row.downloads) == ("f1", None, 10)


def test_picked_config_is_kept_on_an_unclear_night():
    before = yesterday(replace(check(), picked_config="en"))
    assert before[0].picked_config == "en"
    assert tonight(before, check(verdict=UNSURE))[0].picked_config == "en"


def test_under_review_hides_the_claim():
    copy = Alternative(LoadSpec("org/copy"), "Used by someone")
    rows = yesterday(check("org/a", BROKEN, "no files", alternative=copy), check("org/b", BROKEN))
    shown = put_under_review(rows, {"org/a"})
    assert (shown[0].status, shown[0].reason) == ("unsure", "Under review after a report")
    assert (shown[0].error, shown[0].alternative) == (None, None)
    assert shown[1] == rows[1]
    assert rows[0].status == "broken"  # the saved result is not rewritten


def test_report_shows_what_really_happened_tonight():
    text = report([check("org/a"), check("org/b", UNSURE, "no answer"), check("org/c", BROKEN, "no files")])
    assert "1 loads, 1 broken, 1 unsure" in text
    assert "org/b" in text and "no answer" in text
    assert "org/c" in text and "no files" in text
    assert "org/a" not in text


def test_removed_dataset_leaves_the_list():
    rows = tonight(yesterday(check("org/a"), check("org/b")), check("org/b"))
    assert [row.spec.dataset for row in rows] == ["org/b"]


def test_changed_settings_start_a_new_history():
    before = yesterday(check(verdict=BROKEN))
    now = replace(check(verdict=UNSURE), spec=LoadSpec("org/d", "en"))
    assert tonight(before, now)[0].status == "unsure"


def hundred(not_loading):
    names = [f"org/{n}" for n in range(100)]
    previous = yesterday(*[check(name) for name in names])
    return previous, [check(name, BROKEN if n < not_loading else LOADS) for n, name in enumerate(names)]


def test_bad_night_boundary():
    assert not is_bad_night(*hundred(5))
    assert is_bad_night(*hundred(6))


def test_total_outage_is_a_bad_night():
    previous, _ = hundred(0)
    assert is_bad_night(previous, [check(row.spec.dataset, UNSURE) for row in previous])


def test_removed_datasets_do_not_make_a_bad_night():
    previous, checks = hundred(0)
    assert not is_bad_night(previous, checks[:50])


def test_first_run_needs_review():
    assert is_bad_night([], [check()])


def test_change_log_lists_only_changes():
    before = yesterday(check("org/a"), check("org/b"))
    now = tonight(before, check("org/a"), check("org/b", BROKEN), check("org/new"))
    assert changes(before, now, TODAY) == [
        {"date": TODAY, "dataset": "org/b", "from": "loads", "to": "broken", "reason": BROKEN.reason},
        {"date": TODAY, "dataset": "org/new", "from": "", "to": "loads", "reason": ""},
    ]


def test_save_then_load_returns_the_same_rows(tmp_path):
    copy = Alternative(LoadSpec("org/copy", options={"revision": "r"}), "Used by someone")
    rows = yesterday(check(verdict=BROKEN, alternative=copy), check("org/é"))
    save(tmp_path / "s.json", rows, checked_at="2026-12-23T03:42:00Z", library="5.2.0", held_since=TODAY)
    assert load(tmp_path / "s.json") == {
        "rows": rows, "checked_at": "2026-12-23T03:42:00Z", "library": "5.2.0", "held_since": TODAY,
    }
