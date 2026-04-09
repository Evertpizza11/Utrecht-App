"""
Downloads event images and venue logos to the thumbnails/ folder.
- Event images go to  thumbnails/{date}_{slug}.{ext}
- Venue logos go to   thumbnails/logos/{source_slug}.{ext}
Re-runs are idempotent: existing files are never re-downloaded.
"""

import re
from pathlib import Path
from typing import Optional

import requests

from schemas import Event

THUMBNAILS_DIR = Path(__file__).parent / "thumbnails"
LOGOS_DIR = THUMBNAILS_DIR / "logos"
PROJECT_ROOT = Path(__file__).parent

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}
_TIMEOUT = 15
_VALID_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg", ".ico"}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:60]


def _ext(url: str) -> str:
    suffix = Path(url.split("?")[0]).suffix.lower()
    return suffix if suffix in _VALID_EXTS else ".jpg"


def _download(url: str, dest: Path) -> Optional[str]:
    """Download url → dest. Returns relative path string or None on failure."""
    if dest.exists():
        return str(dest.relative_to(PROJECT_ROOT))
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=_TIMEOUT, stream=True)
        resp.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(resp.content)
        return str(dest.relative_to(PROJECT_ROOT))
    except Exception as exc:
        print(f"  [download] FAILED {url!r}: {exc}")
        return None


def download_logo(source_name: str, logo_url: str) -> Optional[str]:
    """Download a venue logo. Returns relative path or None."""
    dest = LOGOS_DIR / f"{_slug(source_name)}{_ext(logo_url)}"
    return _download(logo_url, dest)


def download_one(event: Event) -> Optional[str]:
    """Download the event's own image. Returns relative path or None."""
    if not event.image_url or not event.image_url.startswith("http"):
        return None
    dest = THUMBNAILS_DIR / f"{event.date}_{_slug(event.title)}{_ext(event.image_url)}"
    return _download(event.image_url, dest)


def download_all(events: list[Event], logo_map: dict[str, str] | None = None) -> list[Event]:
    """
    Download thumbnails for all events.
    Falls back to the venue logo when an event has no image.
    logo_map: {source_name: logo_url}
    """
    logo_map = logo_map or {}

    # Pre-download all logos once
    cached_logos: dict[str, Optional[str]] = {}
    if logo_map:
        print("Downloading venue logos ...")
        for source_name, logo_url in logo_map.items():
            cached_logos[source_name] = download_logo(source_name, logo_url)
            print(f"  {source_name}: {cached_logos[source_name] or 'failed'}")

    total = len(events)
    print(f"\nDownloading event thumbnails for {total} events ...")
    for i, event in enumerate(events, 1):
        local = download_one(event)
        if not local:
            local = cached_logos.get(event.source)  # logo fallback
        event.thumbnail = local
        status = local or "no image"
        print(f"  [{i:>3}/{total}] {event.title[:45]:<45}  {status}")

    return events
