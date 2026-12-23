"""Loads real datasets with known answers. Run with: uv run pytest -m live

If one fails, repeat the load by hand first: the dataset may have been repaired.
Answers confirmed by hand on 23 December 2026.
"""

import pytest

from stillloads.models import LoadSpec
from stillloads.runner import Pacer, run_checks

KNOWN = [
    (LoadSpec("openai/gsm8k", "main", "test"), "loads"),
    (LoadSpec("ybisk/piqa"), "broken"),
    (LoadSpec("xnli", "en", "test"), "broken"),
    (LoadSpec("proxectonos/galcola", split="test"), "broken"),
    (LoadSpec("Idavidrein/gpqa"), "locked"),
    (LoadSpec("miulab/tmlu"), "gone"),
]


@pytest.fixture(scope="module")
def results():
    checks = run_checks([spec for spec, _ in KNOWN], {}, Pacer())
    return {check.spec.dataset: check for check in checks}


@pytest.mark.live
@pytest.mark.parametrize("spec,expected", KNOWN, ids=[spec.dataset for spec, _ in KNOWN])
def test_known_answer(results, spec, expected):
    check = results[spec.dataset]
    assert check.verdict.status == expected, check.error


@pytest.mark.live
def test_short_name_finds_its_full_name(results):
    assert results["xnli"].alternative.spec.dataset == "facebook/xnli"
