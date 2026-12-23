import io
import json
import tarfile
from dataclasses import asdict

import pytest

from stillloads.models import LoadSpec
from stillloads.sources import combine, read_archive, specs_from_tasks

T = "lm_eval/tasks/"


def test_archive_paths_are_relative_and_limited_to_tasks():
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name in ("repo-main/lm_eval/tasks/a/a.yaml", "repo-main/README.md"):
            info = tarfile.TarInfo(name)
            info.size = 2
            archive.addfile(info, io.BytesIO(b"hi"))
    buffer.seek(0)
    assert read_archive(buffer) == {T + "a/a.yaml": b"hi"}


def test_include_and_custom_tags():
    files = {
        T + "a/_base": b"dataset_path: org/d\ntest_split: test\ndoc_to_text: !function u.f\n",
        T + "a/a.yaml": b"include: _base\ntask: a\ndataset_name: en\n",
    }
    assert specs_from_tasks(files) == [LoadSpec("org/d", "en", "test", {}, T + "a/a.yaml")]


def test_template_without_task_is_skipped():
    assert specs_from_tasks({T + "_t.yaml": b"dataset_path: org/d\n"}) == []


def test_prefers_first_task_that_names_a_config():
    files = {
        T + "a.yaml": b"task: a\ndataset_path: org/d\n",
        T + "b.yaml": b"task: b\ndataset_path: org/d\ndataset_name: en\nvalidation_split: dev\n",
        T + "c.yaml": b"task: c\ndataset_path: org/d\ndataset_name: fr\n",
    }
    assert specs_from_tasks(files) == [LoadSpec("org/d", "en", "dev", {}, T + "b.yaml")]


def test_keeps_only_file_settings():
    files = {
        T + "a.yaml": b"task: a\ndataset_path: org/d\ndataset_kwargs:\n"
        b"  trust_remote_code: true\n  revision: refs/convert/parquet\n"
    }
    assert specs_from_tasks(files)[0].options == {"revision": "refs/convert/parquet"}


def test_local_file_loaders_are_skipped():
    files = {
        T + f"{name}.yaml": f"task: a\ndataset_path: {name}\n".encode()
        for name in ("json", "csv", "parquet", "text", "arrow")
    }
    assert specs_from_tasks(files) == []


def test_bad_yaml_and_self_include_do_not_stop_the_rest():
    files = {
        T + "a.yaml": b"task: [unclosed\n",
        T + "b.yaml": b"include: b.yaml\ntask: b\n",
        T + "c.yaml": b"include: missing.yaml\ntask: c\ndataset_path: org/good\n",
        T + "d.yaml": b"- just\n- a list\n",
        T + "e.yaml": b"task: e\ndataset_path: ''\n",
    }
    assert [spec.dataset for spec in specs_from_tasks(files)] == ["org/good"]


@pytest.mark.parametrize(
    "content",
    [
        "include: 5",
        "include: yes",
        "released: 2026-13-45",
        "task: x\ndataset_path: org/x\ndataset_kwargs: text",
        "task: x\ndataset_path: org/x\ndataset_kwargs: [a, b]",
        "task: x\ndataset_path: org/x\ndataset_name: 2026-01-01",
        "task: x\ndataset_path: org/x\ntest_split: [a]",
        "a: " + "[" * 5000,
    ],
    ids=lambda content: content[:30],
)
def test_malformed_file_is_skipped(content):
    files = {T + "bad.yaml": content.encode(), T + "good.yaml": b"task: g\ndataset_path: org/good\n"}
    specs = specs_from_tasks(files)
    assert "org/good" in [spec.dataset for spec in specs]
    json.dumps([asdict(spec) for spec in specs])  # can be saved


def test_extra_wins_over_tasks():
    tasks = [LoadSpec("org/z"), LoadSpec("org/d", "en")]
    extra = [LoadSpec("org/d", "fr", source="extra.yml")]
    assert combine(tasks, extra) == [LoadSpec("org/d", "fr", source="extra.yml"), LoadSpec("org/z")]


@pytest.mark.parametrize("name", ["/etc", "../outside", "C:/Users/me/data", "./data", "a/b/c", "https://example.org/x", "a b", "a\n/b"])
def test_only_hub_names_are_accepted(name):
    """The library would load a folder on this computer if the name is a path."""
    files = {T + "bad.yaml": json.dumps({"task": "a", "dataset_path": name}).encode()}
    assert specs_from_tasks(files) == []


def test_settings_that_grow_enormously_are_skipped():
    """342 bytes of YAML would otherwise become 5 million when saved."""
    lines = ["task: a", "dataset_path: org/d", "x0: &a0 [q,q,q,q,q,q,q,q,q,q]"]
    lines += [f"x{n}: &a{n} [{','.join([f'*a{n - 1}'] * 10)}]" for n in range(1, 9)]
    bomb = "\n".join([*lines, "dataset_kwargs: {data_files: *a8}"])
    files = {T + "bomb.yaml": bomb.encode(), T + "good.yaml": b"task: g\ndataset_path: org/good\n"}
    assert [spec.dataset for spec in specs_from_tasks(files)] == ["org/good"]
