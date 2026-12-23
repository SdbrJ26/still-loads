"""Checks every dataset without going over Hugging Face's request limit."""

import logging
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from stillloads.classify import classify, hit_request_limit
from stillloads.hub import fetch_info
from stillloads.models import Alternative, Attempt, Check, HubInfo, LoadSpec, Verdict
from stillloads.worker import run_attempt

LOAD_COST = 4  # limited requests per load, measured on 23 December 2026
INFO_COST = 1
MAX_TRIES = 3
NEEDS_SECOND_ATTEMPT = ("broken", "locked", "gone")
OFFER_ALTERNATIVE = ("broken", "gone")

log = logging.getLogger(__name__)


class OutOfTime(Exception):
    """The run reached its time limit."""


class Pacer:
    """Keeps requests under `limit` in any `window` seconds, across threads.

    After `deadline` seconds it raises OutOfTime instead of allowing more. The
    nightly job is stopped after 120 minutes, and a stopped job saves nothing.
    """

    def __init__(
        self, limit: int = 450, window: float = 300, deadline: float = 90 * 60, clock=time.monotonic, sleep=time.sleep
    ):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._sleep = sleep
        self._end = clock() + deadline
        self._lock = threading.Lock()
        self._spent: deque[tuple[float, int]] = deque()
        self._last_cooldown: float | None = None

    def spend(self, cost: int) -> None:
        """Wait until `cost` more requests fit, then count them."""
        with self._lock:
            while True:
                now = self.clock()
                if now >= self._end:
                    raise OutOfTime
                while self._spent and now - self._spent[0][0] >= self.window:
                    self._spent.popleft()
                if sum(used for _, used in self._spent) + cost <= self.limit:
                    self._spent.append((now, cost))
                    return
                self._wait(self.window - (now - self._spent[0][0]))

    def cooldown(self, started: float) -> None:
        """Wait a full window after a request-limit error.

        `started` is when the failed attempt began. If another thread has
        finished waiting since then, there is no need to wait again.
        """
        with self._lock:
            if self._last_cooldown is not None and self._last_cooldown > started:
                return
            log.info("Hugging Face limited our requests, waiting %d seconds", self.window)
            self._wait(self.window)
            self._last_cooldown = self.clock()

    def _wait(self, seconds: float) -> None:
        if self.clock() + seconds > self._end:
            raise OutOfTime
        self._sleep(seconds)


def run_checks(
    specs: list[LoadSpec],
    alternatives: dict[str, Alternative],
    pacer: Pacer,
    attempt: Callable[[LoadSpec], Attempt] = run_attempt,
    info: Callable[[str], HubInfo] = fetch_info,
    workers: int = 4,
) -> list[Check]:
    def load(spec: LoadSpec) -> Attempt:
        try:
            for remaining in reversed(range(MAX_TRIES)):
                pacer.spend(LOAD_COST)
                started = pacer.clock()
                result = attempt(spec)
                if not hit_request_limit(result) or not remaining:
                    break
                pacer.cooldown(started)
            return result
        except OutOfTime:
            return Attempt(False, "OutOfTime", "the run reached its time limit")
        except Exception as error:  # one bad dataset must not stop the run
            return Attempt(False, type(error).__name__, str(error))

    def look_up(spec: LoadSpec) -> HubInfo:
        try:
            pacer.spend(INFO_COST)
            return info(spec.dataset)
        except Exception:  # details are nice to have, the run is not
            return HubInfo()

    def add_alternative(check: Check) -> None:
        candidate = alternatives.get(check.spec.dataset) or _full_name(check)
        if candidate and load(candidate.spec).ok:
            check.alternative = candidate

    with ThreadPoolExecutor(workers) as pool:
        log.info("First attempt: %d datasets", len(specs))
        first = list(pool.map(load, specs))
        log.info("Reading dataset details")
        details = list(pool.map(look_up, specs))
        checks = [
            Check(spec, classify(result), result.message, detail, picked_config=result.picked_config)
            for spec, result, detail in zip(specs, first, details)
        ]
        doubtful = [check for check in checks if check.verdict.status in NEEDS_SECOND_ATTEMPT]
        log.info("Second attempt: %d datasets", len(doubtful))
        for check, second in zip(doubtful, pool.map(load, [check.spec for check in doubtful])):
            _confirm(check, second)
        wanted = [check for check in checks if check.verdict.status in OFFER_ALTERNATIVE]
        log.info("Looking for working alternatives: %d datasets", len(wanted))
        list(pool.map(add_alternative, wanted))
    return checks


def _confirm(check: Check, second: Attempt) -> None:
    """Keep a bad verdict only if a second attempt gives the same one."""
    verdict = classify(second)
    if verdict.status == "loads":
        check.verdict, check.error = verdict, None
        check.picked_config = second.picked_config
    elif verdict != check.verdict:
        check.verdict = Verdict("unsure", "Two attempts gave different results")
        check.error = second.message


def _full_name(check: Check) -> Alternative | None:
    full_name = check.info.full_name
    if not full_name or full_name == check.spec.dataset:
        return None
    spec = LoadSpec(full_name, check.spec.config, check.spec.split, check.spec.options)
    return Alternative(spec, "Full name of the same dataset")
