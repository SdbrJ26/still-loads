"""Turns the outcome of one load attempt into a status.

Only errors listed here can mark a dataset as broken, gone, or locked.
Anything else is "unsure", because a false "broken" is the worst mistake
this project can make.
"""

import re

from stillloads.models import Attempt, Verdict

REQUEST_LIMIT = re.compile(r"\b429\b|too many requests|rate limit", re.IGNORECASE)

# Text in the error message -> what it means.
RULES = [
    ("is a gated dataset on the Hub",
     Verdict("locked", "Needs access approval from the owner")),
    ("doesn't exist on the Hub or cannot be accessed",
     Verdict("gone", "Deleted or private")),
    ("Dataset scripts are no longer supported",
     Verdict("broken", "Uses an old loader file the current library rejects")),
    ("Repository id must be 'namespace/name'",
     Verdict("broken", "Uses an old short name the current library rejects")),
    ("BuilderConfig '",
     Verdict("broken", "The named configuration no longer exists")),
    ("Bad split: ",
     Verdict("broken", "The named split no longer exists")),
    ("No (supported) data files found",
     Verdict("broken", "Its data files are missing")),
]


def hit_request_limit(attempt: Attempt) -> bool:
    return not attempt.ok and bool(REQUEST_LIMIT.search(attempt.message or ""))


def classify(attempt: Attempt) -> Verdict:
    if attempt.ok:
        return Verdict("loads")
    if hit_request_limit(attempt):  # must stay first: a limit is never "broken"
        return Verdict("unsure", "Hugging Face limited our requests")
    if attempt.error_type == "Timeout":
        return Verdict("unsure", "Took too long to answer")
    message = attempt.message or ""
    for text, verdict in RULES:
        if text in message:
            return Verdict(verdict.status, verdict.reason)
    return Verdict("unsure", "An error we have not seen before")
