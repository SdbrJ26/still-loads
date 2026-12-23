import threading

import pytest

from stillloads.models import Alternative, Attempt, HubInfo, LoadSpec
from stillloads.runner import Pacer, run_checks

OK = Attempt(True)
OLD_LOADER = Attempt(False, "RuntimeError", "Dataset scripts are no longer supported, but found d.py")
LOCKED = Attempt(False, "DatasetNotFoundError", "Dataset 'org/d' is a gated dataset on the Hub.")
LIMIT = Attempt(False, "HfHubHTTPError", "429 Too Many Requests")
SPEC = LoadSpec("org/d")


class Clock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class FakeLoads:
    """Returns prepared attempts per dataset; the last one repeats."""

    def __init__(self, **by_name):
        self.by_name = {name: list(attempts) for name, attempts in by_name.items()}
        self.lock = threading.Lock()
        self.asked = []

    def __call__(self, spec):
        with self.lock:
            self.asked.append(spec)
            attempts = self.by_name[spec.dataset.replace("/", "_")]
            answer = attempts.pop(0) if len(attempts) > 1 else attempts[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def clock():
    return Clock()


def run(clock, loads, specs=(SPEC,), alternatives=None, info=lambda name: HubInfo()):
    pacer = Pacer(clock=clock.time, sleep=clock.sleep)
    return run_checks(list(specs), alternatives or {}, pacer, attempt=loads, info=info)


def test_pacer_never_exceeds_limit(clock):
    pacer = Pacer(limit=450, window=300, clock=clock.time, sleep=clock.sleep)
    spent = []
    for _ in range(300):
        pacer.spend(4)
        spent.append(clock.now)
        clock.now += 0.5
    for start in spent:
        assert sum(4 for moment in spent if start <= moment < start + 300) <= 450
    assert clock.now < 1000  # 1200 requests fit in three windows, so it does not wait needlessly


def test_two_matching_failures_are_broken(clock):
    loads = FakeLoads(org_d=[OLD_LOADER])
    [check] = run(clock, loads)
    assert check.verdict.status == "broken"
    assert check.error == OLD_LOADER.message
    assert len(loads.asked) == 2


def test_fail_then_load_is_loads(clock):
    [check] = run(clock, FakeLoads(org_d=[OLD_LOADER, OK]))
    assert (check.verdict.status, check.error) == ("loads", None)


def test_two_different_failures_are_unsure(clock):
    [check] = run(clock, FakeLoads(org_d=[OLD_LOADER, LOCKED]))
    assert check.verdict.status == "unsure"
    assert check.verdict.reason == "Two attempts gave different results"


def test_request_limit_waits_and_retries(clock):
    [check] = run(clock, FakeLoads(org_d=[LIMIT, OK]))
    assert check.verdict.status == "loads"
    assert clock.sleeps == [300]


def test_request_limit_three_times_is_unsure(clock):
    loads = FakeLoads(org_d=[LIMIT])
    [check] = run(clock, loads)
    assert (check.verdict.status, check.verdict.reason) == ("unsure", "Hugging Face limited our requests")
    assert len(loads.asked) == 3


def test_simultaneous_limits_share_one_wait(clock):
    pacer = Pacer(clock=clock.time, sleep=clock.sleep)
    pacer.cooldown(started=0)
    pacer.cooldown(started=0)  # this attempt began before the wait that just ended
    assert clock.sleeps == [300]


def test_attempt_that_raises_does_not_stop_the_run(clock):
    loads = FakeLoads(org_a=[OK], org_b=[OSError("no more processes")], org_c=[OK])
    checks = run(clock, loads, [LoadSpec("org/a"), LoadSpec("org/b"), LoadSpec("org/c")])
    assert [check.verdict.status for check in checks] == ["loads", "unsure", "loads"]


def test_short_name_offers_full_name_that_loads(clock):
    short_name = Attempt(False, "HfUriError", "Repository id must be 'namespace/name', got 'xnli'.")
    loads = FakeLoads(xnli=[short_name], facebook_xnli=[OK])
    [check] = run(clock, loads, [LoadSpec("xnli", "en", "test")], info=lambda name: HubInfo("facebook/xnli", 5, "f"))
    assert check.alternative == Alternative(
        LoadSpec("facebook/xnli", "en", "test"), "Full name of the same dataset"
    )
    assert check.info.downloads == 5


def test_alternative_that_fails_is_hidden(clock):
    known = {"org/d": Alternative(LoadSpec("org/copy"), "Used by someone")}
    [check] = run(clock, FakeLoads(org_d=[OLD_LOADER], org_copy=[OLD_LOADER]), alternatives=known)
    assert check.alternative is None


def test_known_alternative_that_loads_is_offered(clock):
    known = {"org/d": Alternative(LoadSpec("org/copy"), "Used by someone")}
    [check] = run(clock, FakeLoads(org_d=[OLD_LOADER], org_copy=[OK]), alternatives=known)
    assert check.alternative == known["org/d"]


def test_failed_details_lookup_does_not_stop_the_run(clock):
    def info(name):
        raise ValueError("cut off")

    [check] = run(clock, FakeLoads(org_d=[OK]), info=info)
    assert (check.verdict.status, check.info) == ("loads", HubInfo())


def test_run_ends_at_its_deadline(clock):
    """Every load is refused at once: this used to take 19 hours."""
    names = [LoadSpec(f"org/{n}") for n in range(417)]
    pacer = Pacer(deadline=5400, clock=clock.time, sleep=clock.sleep)
    checks = run_checks(names, {}, pacer, attempt=lambda spec: LIMIT, info=lambda name: HubInfo())
    assert clock.now <= 5400
    assert {check.verdict.status for check in checks} == {"unsure"}
    assert checks[-1].verdict.reason == "We ran out of time tonight"


def test_datasets_checked_before_the_deadline_keep_their_answer(clock):
    def slow(spec):
        clock.now += 60
        return OK

    names = [LoadSpec(f"org/{n}") for n in range(20)]
    pacer = Pacer(deadline=600, clock=clock.time, sleep=clock.sleep)
    checks = run_checks(names, {}, pacer, attempt=slow, info=lambda name: HubInfo(), workers=1)
    assert [check.verdict.status for check in checks] == ["loads"] * 10 + ["unsure"] * 10


def test_picked_config_is_passed_on(clock):
    [check] = run(clock, FakeLoads(org_d=[Attempt(True, picked_config="en")]))
    assert check.picked_config == "en"
