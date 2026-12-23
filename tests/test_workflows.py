"""The job that reads strangers' data must not be able to reach the one that publishes."""

from pathlib import Path

import pytest
import yaml

FOLDER = Path(__file__).parent.parent / ".github" / "workflows"
WORKFLOWS = {path.name: yaml.safe_load(path.read_text(encoding="utf-8")) for path in FOLDER.glob("*.yml")}
STEPS = [
    (f"{name}:{job}", step)
    for name, workflow in WORKFLOWS.items()
    for job, content in workflow["jobs"].items()
    for step in content["steps"]
]


def test_check_job_can_only_read():
    nightly = WORKFLOWS["nightly.yml"]
    assert nightly["permissions"] == {}
    assert nightly["jobs"]["check"]["permissions"] == {"contents": "read"}


def test_no_job_uses_a_shared_cache():
    installs = [(where, step) for where, step in STEPS if "setup-uv" in step.get("uses", "")]
    assert len(installs) == 3
    for where, step in installs:
        assert step.get("with", {}).get("enable-cache") is False, where


def test_results_are_not_unpacked_into_the_repository():
    [step] = [step for _, step in STEPS if "download-artifact" in step.get("uses", "")]
    assert step["with"]["path"].startswith("${{ runner.temp }}")


@pytest.mark.parametrize("where,step", STEPS, ids=lambda value: value if isinstance(value, str) else "")
def test_steps_are_pinned_to_an_exact_version(where, step):
    if "uses" in step:
        assert len(step["uses"].split("@")[1]) == 40
