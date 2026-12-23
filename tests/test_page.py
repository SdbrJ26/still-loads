import re
from html import unescape
from urllib.parse import parse_qs, urlparse

from stillloads.models import Alternative, LoadSpec, Row
from stillloads.page import build, render, repeat_code

REPO = "someone/still-loads"


def row(name="org/d", status="loads", downloads=10, **changes):
    values = dict(
        spec=LoadSpec(name), status=status, reason="", error=None, since="2026-12-23",
        last_confirmed="2026-12-24", full_name=name, downloads=downloads, fingerprint="f",
        data_changed_on=None, alternative=None, picked_config=None,
    )
    return Row(**{**values, **changes})


def results(*rows, held_since=None):
    return {"rows": list(rows), "checked_at": "2026-12-24T03:42:10Z", "library": "5.2.0", "held_since": held_since}


def text(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)))


def test_repeat_code():
    assert repeat_code(LoadSpec("ybisk/piqa")) == 'load_dataset("ybisk/piqa", streaming=True)'
    assert repeat_code(LoadSpec("openai/gsm8k", "main", "test")) == (
        'load_dataset("openai/gsm8k", "main", split="test", streaming=True)'
    )
    assert repeat_code(LoadSpec("a/b", options={"revision": "r", "data_files": {"test": "t.parquet"}})) == (
        'load_dataset("a/b", revision="r", data_files={"test": "t.parquet"}, streaming=True)'
    )


def test_broken_first_then_downloads():
    html = render(results(
        row("a/loads", "loads", 999), row("a/unsure", "unsure"), row("a/locked", "locked"),
        row("a/gone", "gone", None), row("a/few", "broken", 1), row("a/unknown", "broken", None),
        row("a/many", "broken", 50),
    ), {}, REPO)
    assert re.findall(r'data-name="([^"]+)"', html) == [
        "a/many", "a/few", "a/unknown", "a/gone", "a/locked", "a/unsure", "a/loads",
    ]


def test_html_in_name_and_error_is_text():
    bad = "<script>alert(1)</script>"
    html = render(results(row(bad, "broken", error=bad, reason=bad)), {}, REPO)
    assert bad not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_every_row_and_status_word_is_in_the_html():
    page = text(render(results(row("a/x", "broken"), row("a/y", "loads"), row("a/z", "loads")), {}, REPO))
    for words in ("Broken a/x", "Loads a/y", "Loads a/z", "All 3", "Broken 1", "Loads 2", "Gone 0"):
        assert words in page


def test_missing_downloads_shows_unknown():
    page = text(render(results(row("a/x", downloads=None), row("a/y", downloads=1994511)), {}, REPO))
    assert "a/x unknown" in page
    assert "a/y 1,994,511" in page


def test_mistake_link_is_prefilled():
    html = render(results(row("a/x & y", "broken", reason="Its data files are missing")), {}, REPO)
    link = unescape(re.search(r'href="(https://github.com/[^"]*/issues/new[^"]*)"', html).group(1))
    assert link.startswith(f"https://github.com/{REPO}/issues/new?title=")
    query = parse_qs(urlparse(link).query)
    assert query["title"] == ["Wrong result: a/x & y"]
    assert "Broken. Its data files are missing" in query["body"][0]


def test_bad_night_and_first_run_messages():
    held = text(render(results(row(), held_since="2026-12-25"), {}, REPO))
    assert "Last night's check was unreliable, so these are the results from 24 December 2026." in held
    assert "The first results are waiting for review." in text(render(None, {}, REPO))
    normal = text(render(results(row()), {}, REPO))
    assert "unreliable" not in normal
    assert "Last check finished 24 December 2026, 03:42 UTC" in normal


def test_data_changed_date_is_shown():
    assert "Data changed on 20 December 2026" in text(render(results(row(data_changed_on="2026-12-20")), {}, REPO))


def test_link_to_work_by_other_people():
    fix, issue = "https://github.com/o/r/pull/1", "https://github.com/o/r/issues/2"
    html = render(results(row("a/x", "broken"), row("a/y", "gone")), {"a/x": fix, "a/y": issue}, REPO)
    assert f'<a href="{fix}">Fix proposed</a>' in html
    assert f'<a href="{issue}">Already reported</a>' in html


def test_link_disappears_once_the_dataset_loads():
    link = "https://github.com/o/r/pull/1"
    assert link not in render(results(row("a/x", "loads")), {"a/x": link}, REPO)


def test_alternative_says_what_was_and_was_not_checked():
    copy = Alternative(LoadSpec("org/copy"), "Used by someone")
    page = text(render(results(row(status="broken", alternative=copy)), {}, REPO))
    assert 'load_dataset("org/copy", streaming=True)' in page
    assert "Used by someone. Loaded last night. Contents not compared with the original." in page

    same = Alternative(LoadSpec("facebook/xnli"), "Full name of the same dataset")
    page = text(render(results(row("xnli", "broken", full_name="facebook/xnli", alternative=same)), {}, REPO))
    assert "Full name of the same dataset. Loaded last night." in page
    assert "not compared" not in page.split("How this works")[0]


def test_extra_settings_are_mentioned():
    spec = LoadSpec("org/d", options={"revision": "r"})
    assert "Loaded with extra settings" in text(render(results(row(spec=spec)), {}, REPO))


def test_code_line_shows_the_configuration_we_picked():
    # The task named a split but no configuration. We picked "en" and read its first split.
    html = render(results(row(spec=LoadSpec("org/d", split="test"), picked_config="en")), {}, REPO)
    assert 'load_dataset("org/d", "en", streaming=True)' in text(html)


def test_missing_alternative_is_not_called_unknown():
    page = text(render(results(row(status="broken")), {}, REPO))
    assert "No working alternative known." in page


def test_unsure_row_does_not_claim_a_start_date():
    page = text(render(results(row(status="unsure", last_confirmed=None)), {}, REPO))
    assert "Unsure since" not in page
    assert "No clear answer yet." in page


def test_page_says_ai_wrote_the_code():
    assert "AI wrote this code." in text(render(results(row()), {}, REPO))


def test_build_writes_a_complete_site(tmp_path):
    build(tmp_path / "site", results(row()), {}, REPO)
    assert sorted(path.name for path in (tmp_path / "site").iterdir()) == ["index.html", "page.css", "page.js"]
