from datetime import datetime
from itertools import groupby
from pathlib import Path

import streamlit as st

from schemas import DEFAULT_DATA_FILE, Event, load_events

st.set_page_config(page_title="Utrecht Events", layout="wide", page_icon="🎵")

st.markdown("""
<style>
    /* Layout */
    .block-container { padding: 2rem 3rem; max-width: 1100px; }
    [data-testid="stSidebar"] { background: #0e0e12; }

    /* Date header */
    .date-block { margin-top: 3.5rem; margin-bottom: 1.25rem; }
    .date-eyebrow {
        font-size: 0.7rem;
        font-weight: 700;
        letter-spacing: 0.18em;
        text-transform: uppercase;
        color: #6c6c9a;
        margin-bottom: 0.2rem;
    }
    .date-heading {
        font-size: 1.75rem;
        font-weight: 800;
        color: #f0f0ff;
        margin: 0 0 1rem 0;
        padding-bottom: 0.75rem;
        border-bottom: 1px solid #1e1e2e;
    }

    /* Event card */
    .event-card {
        background: #12121c;
        border: 1px solid #1e1e2e;
        border-radius: 12px;
        padding: 1rem 1.25rem;
        margin-bottom: 0.75rem;
        transition: border-color 0.15s;
    }
    .event-card:hover { border-color: #3a3a6a; }

    .event-title {
        font-size: 1.1rem;
        font-weight: 700;
        color: #e8e8ff;
        margin: 0 0 0.5rem 0;
        line-height: 1.3;
    }
    .event-title a { color: inherit; text-decoration: none; }
    .event-title a:hover { color: #a8a8ff; }

    .badges { display: flex; flex-wrap: wrap; gap: 0.4rem; margin-top: 0.4rem; }
    .badge {
        background: #1a1a2e;
        border: 1px solid #2a2a4a;
        border-radius: 99px;
        padding: 2px 10px;
        font-size: 0.75rem;
        color: #8888bb;
        white-space: nowrap;
    }

    /* Thumbnail */
    [data-testid="stImage"] img {
        border-radius: 8px !important;
        object-fit: cover;
        width: 100%;
        aspect-ratio: 4/3;
    }
    .img-placeholder {
        background: #1a1a2e;
        border-radius: 8px;
        min-height: 110px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 2rem;
        color: #333;
    }

    /* Sidebar */
    [data-testid="stSidebar"] .stButton button {
        background: #1e1e3a;
        border: 1px solid #3a3a6a;
        color: #c0c0e0;
        border-radius: 8px;
    }
    .sidebar-hint {
        font-size: 0.78rem;
        color: #555;
        line-height: 1.5;
        margin-top: 1rem;
    }
</style>
""", unsafe_allow_html=True)


# ── Sidebar ──────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("### Utrecht Events")
    st.markdown(
        "<p class='sidebar-hint'>Data is loaded from <code>data/data.json</code>.<br>"
        "Run <code>python main.py</code> to refresh.</p>",
        unsafe_allow_html=True,
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def fmt_date(iso: str) -> tuple[str, str]:
    """Returns (eyebrow, heading) e.g. ('THURSDAY', '9 April 2026')"""
    try:
        d = datetime.strptime(iso, "%Y-%m-%d")
        return d.strftime("%A").upper(), d.strftime("%-d %B %Y")
    except ValueError:
        return "", iso


def valid_url(s: str | None) -> bool:
    return bool(s and isinstance(s, str) and s.startswith("http"))


# ── Load data ─────────────────────────────────────────────────────────────────

if not DEFAULT_DATA_FILE.exists():
    st.error("No data yet — run `python main.py` first to scrape events.")
    st.stop()

events: list[Event] = load_events(DEFAULT_DATA_FILE)

if not events:
    st.warning("`data/data.json` is empty — run `python main.py` to scrape events.")
    st.stop()

st.markdown(
    f"<p style='color:#444;font-size:0.8rem;margin-bottom:2rem'>"
    f"{len(events)} events · {DEFAULT_DATA_FILE}</p>",
    unsafe_allow_html=True,
)


# ── Render ────────────────────────────────────────────────────────────────────

for date_key, group in groupby(events, key=lambda e: e.date):
    date_events = list(group)
    eyebrow, heading = fmt_date(date_key)

    st.markdown(
        f"<div class='date-block'>"
        f"<div class='date-eyebrow'>{eyebrow}</div>"
        f"<div class='date-heading'>{heading}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    for event in date_events:
        col_img, col_info = st.columns([1, 4], gap="large")

        with col_img:
            img_src = event.thumbnail if event.thumbnail and Path(event.thumbnail).exists() else None
            if not img_src and valid_url(event.image_url):
                img_src = event.image_url

            if img_src:
                st.image(img_src, use_container_width=True)
            else:
                st.markdown(
                    "<div class='img-placeholder'>🎵</div>",
                    unsafe_allow_html=True,
                )

        with col_info:
            title_html = (
                f"<a href='{event.url}' target='_blank'>{event.title}</a>"
                if valid_url(event.url) else event.title
            )
            badges = []
            if event.time:
                badges.append(f"⏰ {event.time}")
            if event.category:
                badges.append(f"🎭 {event.category}")
            if event.source:
                badges.append(f"📍 {event.source}")

            badge_html = "".join(f"<span class='badge'>{b}</span>" for b in badges)

            st.markdown(
                f"<div class='event-card'>"
                f"<p class='event-title'>{title_html}</p>"
                f"<div class='badges'>{badge_html}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )
