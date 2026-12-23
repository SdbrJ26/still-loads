import pytest

from stillloads.classify import classify
from stillloads.models import Attempt, Verdict

# Real messages recorded with datasets 5.2.0 on 23 December 2026.
CASES = [
    (True, None, None, "loads", ""),
    (False, "RuntimeError", "Dataset scripts are no longer supported, but found piqa.py",
     "broken", "Uses an old loader file the current library rejects"),
    (False, "HfUriError",
     "Invalid HF URI 'hf://datasets/xnli@b8dd/.huggingface.yaml'. "
     "Repository id must be 'namespace/name', got 'xnli'.",
     "broken", "Uses an old short name the current library rejects"),
    (False, "ValueError", "BuilderConfig 'nope' not found. Available: ['main', 'socratic']",
     "broken", "The named configuration no longer exists"),
    (False, "ValueError", "Bad split: nope. Available splits: ['train', 'test']",
     "broken", "The named split no longer exists"),
    (False, "DataFilesNotFoundError", "No (supported) data files found in Kokolipa/github-issues",
     "broken", "Its data files are missing"),
    (False, "FileNotFoundError",
     "Couldn't find any data file at ~/proxectonos/galcola. Couldn't find 'proxectonos/galcola' on the "
     "Hugging Face Hub either: FileNotFoundError: Unable to find 'hf://datasets/proxectonos/galcola@93093b/dev.tsv' "
     "with any supported extension ['.csv', '.tsv']",
     "broken", "Its settings name a data file that does not exist"),
    (False, "FileNotFoundError", "Unable to find '/tmp/still-loads/dev.tsv' with any supported extension",
     "unsure", "An error we have not seen before"),
    (False, "DatasetNotFoundError",
     "Dataset 'Idavidrein/gpqa' is a gated dataset on the Hub. You must be authenticated to access it.",
     "locked", "Needs access approval from the owner"),
    (False, "DatasetNotFoundError",
     "Dataset 'miulab/tmlu' doesn't exist on the Hub or cannot be accessed.",
     "gone", "Deleted or private"),
    (False, "HfHubHTTPError", "429 Too Many Requests: you have reached your 'api' rate limit.",
     "unsure", "Hugging Face limited our requests"),
    (False, "DataFilesNotFoundError", "No (supported) data files found: 429 Too Many Requests",
     "unsure", "Hugging Face limited our requests"),
    (False, "HfUriError",
     "Invalid HF URI 'hf://datasets/anli@8e429d/.huggingface.yaml'. "
     "Repository id must be 'namespace/name', got 'anli'.",
     "broken", "Uses an old short name the current library rejects"),
    (False, "Timeout", "no answer after 120 seconds", "unsure", "Took too long to answer"),
    (False, "RequestLimit", "429 Too Many Requests", "unsure", "Hugging Face limited our requests"),
    (False, "ServerTrouble", "HTTP 503, then: BuilderConfig 'main' not found",
     "unsure", "Hugging Face had a problem during the test"),
    (False, "OutOfTime", "the run reached its time limit", "unsure", "We ran out of time tonight"),
    (False, "KeyError", "'something new'", "unsure", "An error we have not seen before"),
]


@pytest.mark.parametrize("ok,error_type,message,status,reason", CASES)
def test_classify(ok, error_type, message, status, reason):
    assert classify(Attempt(ok, error_type, message)) == Verdict(status, reason)
