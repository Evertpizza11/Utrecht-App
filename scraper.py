import asyncio
import json
import re
from dataclasses import dataclass, field as dc_field
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import yaml
from bs4 import BeautifulSoup, Tag
from playwright.async_api import async_playwright

from schemas import Event

CONFIG_PATH = Path(__file__).parent / "config.yaml"

DUTCH_MONTHS = {
    "jan": 1,  "januari": 1,
    "feb": 2,  "februari": 2,
    "mrt": 3,  "maart": 3,
    "apr": 4,  "april": 4,
    "mei": 5,
    "jun": 6,  "juni": 6,
    "jul": 7,  "juli": 7,
    "aug": 8,  "augustus": 8,
    "sep": 9,  "sept": 9,  "september": 9,
    "okt": 10, "oktober": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
DAY_NAMES = {
    "ma", "di", "wo", "do", "vr", "za", "zo",
    "maandag", "dinsdag", "woensdag", "donderdag",
    "vrijdag", "zaterdag", "zondag",
}

_TIME_RE = re.compile(r"\b([01]?\d|2[0-3]):[0-5]\d\b")


# ---------------------------------------------------------------------------
# Site configuration
# ---------------------------------------------------------------------------

@dataclass
class SiteConfig:
    """
    Selector hints passed to the general parser.
    Overrides only what you specify — everything else falls back to defaults.
    """
    source_name: str
    base_url: str = ""
    # Container selectors tried in order; first non-empty match wins
    containers: list[str] = dc_field(default_factory=list)
    # Field selectors — leave empty to use defaults
    title_sel: str = ""
    date_sel: str = ""
    time_sel: str = ""
    cat_sel: str = ""


# Default selectors used when a SiteConfig field is empty
_DEFAULT_CONTAINERS = [
    "article[class*='event']", "article[class*='agenda']", "article[class*='programma']",
    "li[class*='event']", "li[class*='agenda']", "li[class*='programma']",
    "[class*='event-card']", "[class*='event-item']",
    "[class*='agenda-item']", "[class*='agenda__item']",
    "[class*='program-item']", "[class*='programma-item']",
]
_DEFAULT_TITLE = "h2, h3, h4, [class*='title'], [class*='naam'], [class*='name']"
_DEFAULT_DATE  = "time, [class*='date'], [class*='datum']"
_DEFAULT_TIME  = "[class*='time'], [class*='tijd'], [class*='aanvang'], [class*='start']"
_DEFAULT_CAT   = "[class*='category'], [class*='genre'], [class*='tag'], [class*='label'], [class*='type']"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_config() -> list[dict]:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f).get("sources", [])


def load_logo_map() -> dict[str, str]:
    """Returns {source_name: logo_url} for all sources that have a logo key."""
    return {s["name"]: s["logo"] for s in _load_config() if s.get("logo")}


def _base_url(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def _abs(href: str, base: str) -> str:
    if not href:
        return href
    if href.startswith("http"):
        return href
    if href.startswith("/"):
        return base.rstrip("/") + href
    return href


def _parse_dutch_date(text: str) -> Optional[str]:
    text = text.lower().strip()
    for day in DAY_NAMES:
        text = re.sub(rf"\b{day}\b", "", text)
    parts = text.split()
    try:
        day = int(parts[0])
        month = DUTCH_MONTHS.get(parts[1])
        year = int(parts[2]) if len(parts) > 2 else datetime.now().year
        if month:
            return f"{year:04d}-{month:02d}-{day:02d}"
    except (IndexError, ValueError):
        pass
    return None


def _iso_date(raw: str) -> str:
    """Best-effort ISO date from any string."""
    # Already ISO
    m = re.search(r"\d{4}-\d{2}-\d{2}", raw)
    if m:
        return m.group()
    # Dutch text date
    dutch = _parse_dutch_date(raw)
    if dutch:
        return dutch
    return "9999-99-99"


async def _fetch(url: str) -> str:
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        ctx = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        )
        page = await ctx.new_page()
        await page.goto(url, wait_until="networkidle", timeout=60_000)
        await page.wait_for_timeout(2_000)
        html = await page.content()
        await browser.close()
        return html


# ---------------------------------------------------------------------------
# General parser  (strategy 1: JSON-LD,  strategy 2: HTML heuristics)
# ---------------------------------------------------------------------------

def _parse_jsonld(soup: BeautifulSoup, source_name: str, base: str) -> list[Event]:
    events: list[Event] = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except json.JSONDecodeError:
            continue

        # Support both a single object and a list / @graph
        items: list[dict] = []
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            items = data.get("@graph", [data])

        for item in items:
            typ = item.get("@type", "")
            if typ not in ("Event", "MusicEvent", "TheaterEvent", "ExhibitionEvent"):
                # Also look one level deeper for ItemList
                if typ == "ItemList":
                    for el in item.get("itemListElement", []):
                        if isinstance(el, dict) and el.get("@type") in (
                            "Event", "MusicEvent", "TheaterEvent"
                        ):
                            items.append(el)
                continue

            title = item.get("name", "").strip()
            if not title:
                continue

            start = item.get("startDate", "")
            date_iso = start[:10] if start else "9999-99-99"
            time_str = start[11:16] if len(start) > 10 else None

            image = item.get("image")
            if isinstance(image, dict):
                image = image.get("url") or image.get("@id")
            elif isinstance(image, list):
                image = image[0] if image else None
            if isinstance(image, dict):
                image = image.get("url")
            if image:
                image = _abs(str(image), base)

            url = item.get("url") or item.get("@id")
            if url:
                url = _abs(str(url), base)

            # Category from performer, genre, or organizer
            category = None
            for key in ("genre", "performer", "organizer"):
                val = item.get(key)
                if not val:
                    continue
                if isinstance(val, str):
                    category = val
                elif isinstance(val, dict):
                    category = val.get("name")
                elif isinstance(val, list) and val:
                    first = val[0]
                    category = first.get("name") if isinstance(first, dict) else str(first)
                if category:
                    break

            events.append(Event(
                title=title,
                date=date_iso,
                date_display=date_iso,
                time=time_str,
                category=category,
                image_url=image,
                url=url,
                source=source_name,
            ))
    return events


def _extract_item(item: Tag, cfg: SiteConfig) -> Optional[Event]:
    """Extract one Event from a BeautifulSoup Tag using SiteConfig selectors."""
    title_sel = cfg.title_sel or _DEFAULT_TITLE
    title_el = item.select_one(title_sel)
    if not title_el:
        return None
    title = title_el.get_text(strip=True)
    if not title:
        return None

    # Image — prefer data-src (lazy load) then src
    img = item.select_one("img")
    image_url = None
    if img:
        image_url = img.get("data-src") or img.get("data-lazy-src") or img.get("src")
    if image_url:
        image_url = _abs(str(image_url), cfg.base_url)
    # Discard placeholder / base64 / relative-only
    if image_url and not image_url.startswith("http"):
        image_url = None

    # Date
    date_sel = cfg.date_sel or _DEFAULT_DATE
    date_el = item.select_one(date_sel)
    raw_date = ""
    if date_el:
        raw_date = date_el.get("datetime") or date_el.get_text(strip=True)
    date_iso = _iso_date(raw_date)

    # Time — only accept HH:MM patterns, ignore date strings
    time_sel = cfg.time_sel or _DEFAULT_TIME
    time_el = item.select_one(time_sel)
    time_str = None
    if time_el:
        m = _TIME_RE.search(time_el.get_text())
        time_str = m.group() if m else None

    # Category
    cat_sel = cfg.cat_sel or _DEFAULT_CAT
    cat_el = item.select_one(cat_sel)
    category = cat_el.get_text(strip=True) if cat_el else None

    # URL
    link = item.select_one("a[href]")
    href = _abs(link["href"], cfg.base_url) if link else None

    return Event(
        title=title,
        date=date_iso,
        date_display=raw_date or date_iso,
        time=time_str,
        category=category,
        image_url=image_url,
        url=href,
        source=cfg.source_name,
    )


def general_parser(html: str, cfg: SiteConfig) -> list[Event]:
    """
    Two-stage general parser:
      1. JSON-LD structured data  (fast, reliable when present)
      2. HTML heuristics          (fallback using SiteConfig selectors)
    """
    soup = BeautifulSoup(html, "lxml")

    # 1. JSON-LD
    events = _parse_jsonld(soup, cfg.source_name, cfg.base_url)
    if events:
        print(f"    → JSON-LD: {len(events)} events")
        return events

    # 2. HTML: try container selectors in order
    containers = cfg.containers or _DEFAULT_CONTAINERS
    items: list[Tag] = []
    for sel in containers:
        items = soup.select(sel)
        if items:
            print(f"    → HTML selector '{sel}': {len(items)} items")
            break

    if not items:
        print("    → No event containers found.")
        return []

    events = []
    for item in items:
        event = _extract_item(item, cfg)
        if event:
            events.append(event)
    return events


# ---------------------------------------------------------------------------
# Site-specific wrappers  (add one per venue once general_parser falls short)
# ---------------------------------------------------------------------------

def _parse_tivolivredenburg(html: str) -> list[Event]:
    return general_parser(html, SiteConfig(
        source_name="TivoliVredenburg",
        base_url="https://www.tivolivredenburg.nl",
        containers=[
            "article.agenda-item",
            ".agenda__item",
            "[class*='agenda-item']",
            "[class*='event-card']",
            "article[class*='event']",
            "li[class*='agenda']",
        ],
    ))


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

PARSERS: dict[str, callable] = {
    "tivolivredenburg": _parse_tivolivredenburg,
    # "general" is handled dynamically in scrape_all() using SiteConfig
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def scrape_all() -> list[Event]:
    sources = _load_config()
    all_events: list[Event] = []

    for source in sources:
        name = source["name"]
        url = source["url"]
        parser_key = source.get("parser", name.lower().replace(" ", ""))

        if parser_key in PARSERS:
            parse = PARSERS[parser_key]
        else:
            if parser_key != "general":
                print(f"[{name}] No parser for '{parser_key}' — using general parser.")
            cfg = SiteConfig(source_name=name, base_url=_base_url(url))
            parse = lambda h, c=cfg: general_parser(h, c)

        print(f"\n[{name}] Fetching {url} ...")
        try:
            html = asyncio.run(_fetch(url))
            events = parse(html)
            print(f"[{name}] → {len(events)} events found.")
            all_events.extend(events)
        except Exception as exc:
            print(f"[{name}] ERROR: {exc}")

    return sorted(all_events, key=lambda e: e.date)
