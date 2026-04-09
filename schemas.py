"""
Data model for scraped events.

JSON structure per event:
{
    "title":        str,          # event name
    "date":         str,          # ISO-8601 date "YYYY-MM-DD" (used for sorting)
    "date_display": str,          # human-readable date from the source page
    "time":         str | null,   # start time, e.g. "20:00"
    "category":     str | null,   # genre / type label
    "image_url":    str | null,   # original remote image URL
    "thumbnail":    str | null,   # local path relative to project root, e.g. "thumbnails/2025-01-10_event.jpg"
    "url":          str | null,   # link to the event page
    "source":       str           # scraper source name, e.g. "TivoliVredenburg"
}
"""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).parent / "data"
DEFAULT_DATA_FILE = DATA_DIR / "data.json"


@dataclass
class Event:
    title: str
    date: str           # ISO YYYY-MM-DD
    date_display: str
    time: Optional[str]
    category: Optional[str]
    image_url: Optional[str]            # remote URL
    url: Optional[str]
    source: str
    thumbnail: Optional[str] = None     # local path, populated after download

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Event":
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in d.items() if k in known})


def save_events(events: list[Event], path: Path = DEFAULT_DATA_FILE) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([e.to_dict() for e in events], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Saved {len(events)} events → {path}")


def load_events(path: Path = DEFAULT_DATA_FILE) -> list[Event]:
    return [Event.from_dict(d) for d in json.loads(Path(path).read_text(encoding="utf-8"))]
