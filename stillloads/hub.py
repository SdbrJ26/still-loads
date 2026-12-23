"""Reads a dataset's full name, monthly downloads, and data fingerprint."""

import hashlib
import json
from fnmatch import fnmatchcase
from urllib.parse import quote
from urllib.request import Request, urlopen

from stillloads.models import HubInfo

API = "https://huggingface.co/api/datasets/"
NOT_DATA = (".gitattributes", "license*", "*.md", "*.yaml", "*.yml")


def fetch_info(dataset: str) -> HubInfo:
    request = Request(f"{API}{quote(dataset)}?blobs=true", headers={"User-Agent": "still-loads"})
    try:
        with urlopen(request, timeout=30) as response:
            answer = json.load(response)
    except (OSError, ValueError):  # includes HTTP errors, timeouts, and bad JSON
        return HubInfo()
    if not isinstance(answer, dict):
        return HubInfo()
    files = answer.get("siblings")
    return HubInfo(answer.get("id"), answer.get("downloads"), fingerprint(files) if files else None)


def fingerprint(files: list[dict]) -> str:
    """Changes only when the content or name of a data file changes."""
    lines = sorted(
        f"{file['rfilename']}:{(file.get('lfs') or {}).get('sha256') or file.get('blobId')}"
        for file in files
        if not _is_description(file["rfilename"])
    )
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def _is_description(path: str) -> bool:
    name = path.rsplit("/", 1)[-1].lower()  # same answer on Windows and Linux
    return any(fnmatchcase(name, pattern) for pattern in NOT_DATA)
