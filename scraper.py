import asyncio
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

import yaml
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from schemas import Event

CONFIG_PATH = Path(__file__).parent / "config.yaml"

DUTCH_MONTHS = {
    "januari": 1, "februari": 2, "maart": 3, "april": 4,
    "mei": 5, "juni": 6, "juli": 7, "augustus": 8,
    "september": 9, "oktober": 10, "november": 11, "december": 12,
}

DAY_NAMES = {"ma", "di", "wo", "do", "vr", "za", "zo",
             "maandag", "dinsdag", "woensdag", "donderdag",
             "vrijdag", "zaterdag", "zondag"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_config() -> list[dict]:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f).get("sources", [])


def _parse_dutch_date(text: str) -> Optional[str]:
    """'vr 10 januari 2025' -> '2025-01-10'"""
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
# TivoliVredenburg parser
# ---------------------------------------------------------------------------

def _parse_jsonld(soup: BeautifulSoup, source: str) -> list[Event]:
    """Extract events from JSON-LD <script> blocks (schema.org/Event)."""
    events: list[Event] = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except json.JSONDecodeError:
            continue

        items = data if isinstance(data, list) else [data]
        for item in items:
            if item.get("@type") not in ("Event", "MusicEvent", "TheaterEvent"):
                continue
            title = item.get("name", "")
            if not title:
                continue

            start = item.get("startDate", "")
            date_iso = start[:10] if start else "9999-99-99"
            time_str = start[11:16] if len(start) > 10 else None

            image = item.get("image")
            if isinstance(image, dict):
                image = image.get("url")
            elif isinstance(image, list):
                image = image[0] if image else None

            url = item.get("url") or item.get("@id")

            performer = item.get("performer")
            category = None
            if isinstance(performer, dict):
                category = performer.get("name")
            elif isinstance(performer, list) and performer:
                category = (
                    performer[0].get("name")
                    if isinstance(performer[0], dict)
                    else str(performer[0])
                )

            events.append(Event(
                title=title,
                date=date_iso,
                date_display=date_iso,
                time=time_str,
                category=category,
                image_url=image,
                thumbnail=None,
                url=url,
                source=source,
            ))
    return events


def _parse_tivolivredenburg(html: str) -> list[Event]:
    soup = BeautifulSoup(html, "lxml")

    # 1. Try JSON-LD structured data (most reliable)
    events = _parse_jsonld(soup, source="TivoliVredenburg")
    if events:
        return events

    # 2. Fall back to HTML selectors — try candidates in priority order
    candidates = [
        soup.select("article.agenda-item"),
        soup.select(".agenda__item"),
        soup.select("[class*='agenda-item']"),
        soup.select("[class*='event-card']"),
        soup.select("article[class*='event']"),
        soup.select("li[class*='agenda']"),
        soup.select("li[class*='event']"),
    ]
    items = next((c for c in candidates if c), [])

    events = []
    for item in items:
        title_el = item.select_one("h2, h3, h4, [class*='title'], [class*='naam']")
        if not title_el:
            continue
        title = title_el.get_text(strip=True)
        if not title:
            continue

        # Image — prefer data-src (lazy-loaded) over src
        img = item.select_one("img")
        image_url = None
        if img:
            image_url = img.get("data-src") or img.get("src")

        # Date
        date_el = (
            item.select_one("time") or
            item.select_one("[class*='date']") or
            item.select_one("[class*='datum']")
        )
        raw_date = ""
        if date_el:
            raw_date = date_el.get("datetime") or date_el.get_text(strip=True)
        date_iso = _parse_dutch_date(raw_date) or raw_date[:10]

        # Time
        time_el = (
            item.select_one("[class*='time']") or
            item.select_one("[class*='tijd']") or
            item.select_one("[class*='aanvang']")
        )
        time_str = time_el.get_text(strip=True) if time_el else None

        # Category
        cat_el = (
            item.select_one("[class*='category']") or
            item.select_one("[class*='genre']") or
            item.select_one("[class*='tag']") or
            item.select_one("[class*='label']")
        )
        category = cat_el.get_text(strip=True) if cat_el else None

        # URL
        link = item.select_one("a[href]")
        href = link["href"] if link else None
        if href and href.startswith("/"):
            href = "https://www.tivolivredenburg.nl" + href

        events.append(Event(
            title=title,
            date=date_iso or "9999-99-99",
            date_display=raw_date or date_iso,
            time=time_str,
            category=category,
            image_url=image_url,
            thumbnail=None,
            url=href,
            source="TivoliVredenburg",
        ))

    return events


# ---------------------------------------------------------------------------
# Registry — add a parser function here when adding a new source
# ---------------------------------------------------------------------------

PARSERS: dict[str, callable] = {
    "tivolivredenburg": _parse_tivolivredenburg,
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
        parser = PARSERS.get(parser_key)

        if not parser:
            print(f"[{name}] No parser registered for key '{parser_key}' — skipping.")
            continue

        print(f"[{name}] Fetching {url} ...")
        html = asyncio.run(_fetch(url))
        events = parser(html)
        print(f"[{name}] Found {len(events)} events.")
        all_events.extend(events)

    return sorted(all_events, key=lambda e: e.date)
