"""
Downloads event images and stores them in the thumbnails/ folder.
Filenames are derived from the event date + title slug so re-runs are idempotent.
"""

import re
from pathlib import Path
from typing import Optional

import requests

from schemas import Event

THUMBNAILS_DIR = Path(__file__).parent / "thumbnails"
PROJECT_ROOT = Path(__file__).parent

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}
_TIMEOUT = 15
_VALID_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:60]


def _ext(url: str) -> str:
    suffix = Path(url.split("?")[0]).suffix.lower()
    return suffix if suffix in _VALID_EXTS else ".jpg"


def download_one(event: Event) -> Optional[str]:
    """Download the thumbnail for a single event. Returns local relative path or None."""
    if not event.image_url:
        return None

    THUMBNAILS_DIR.mkdir(exist_ok=True)

    filename = f"{event.date}_{_slug(event.title)}{_ext(event.image_url)}"
    dest = THUMBNAILS_DIR / filename
    rel_path = str(dest.relative_to(PROJECT_ROOT))

    if dest.exists():
        return rel_path  # already downloaded, skip

    try:
        resp = requests.get(event.image_url, headers=_HEADERS, timeout=_TIMEOUT, stream=True)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        return rel_path
    except Exception as exc:
        print(f"  [thumbnail] FAILED {event.title[:40]!r}: {exc}")
        return None


def download_all(events: list[Event]) -> list[Event]:
    """Download thumbnails for all events in-place, returns the same list."""
    total = len(events)
    print(f"Downloading thumbnails for {total} events ...")
    for i, event in enumerate(events, 1):
        local = download_one(event)
        event.thumbnail = local
        status = local or "skipped"
        print(f"  [{i}/{total}] {event.title[:45]:<45}  {status}")
    return events
