# Utrecht Events

A scraper + viewer for live music and event listings in Utrecht.
Scrapes multiple venues, downloads thumbnails, stores everything locally, and shows it in a clean scrollable web UI.

---

## What it does

1. **`python main.py`** — scrapes all configured venues, downloads event images, saves to `data/data.json`
2. **`streamlit run app.py`** — opens a browser UI to browse events by date

---

## Installation (step by step)


### 2. Install Python

Check if you already have it:

```bash
python3 --version
```

If you get `Python 3.11` or higher you can skip this. Otherwise:

```bash
brew install python
```

### 3. Install Poetry

Poetry manages Python dependencies for this project.

```bash
curl -sSL https://install.python-poetry.org | python3 -
```

Then add it to your PATH (the installer will give you the exact line, but usually):

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Add that line to `~/.zshrc` (or `~/.bashrc`) so it survives restarts, then reload:

```bash
source ~/.zshrc
```

Verify it worked:

```bash
poetry --version
```


### 5. Install Python dependencies

```bash
poetry install
```

### 6. Install the Playwright browser

The scraper uses a headless browser to render JavaScript-heavy venue websites.

```bash
poetry run playwright install chromium
```

---

## Running the app

### Step 1 — Scrape events

```bash
poetry run python main.py
```

This fetches events from all venues in `config.yaml`, downloads thumbnails to `thumbnails/`, and saves everything to `data/data.json`.

### Step 2 — View the app

```bash
poetry run streamlit run app.py
```

Opens at [http://localhost:8501](http://localhost:8501). Re-run Step 1 whenever you want fresh data.

---

## Adding a new venue

Open `config.yaml` and add:

```yaml
- name: My Venue
  url: "https://myvenue.nl/agenda/"
  parser: general
  logo: "https://myvenue.nl/apple-touch-icon.png"
```

Run `python main.py`. If it finds 0 events, the general parser couldn't read the HTML structure of that site. In that case, open `scraper.py` and add a site-specific wrapper with a `SiteConfig` pointing at the correct CSS selectors, then change `parser: general` to the new key.

---

## Project structure

```
Utrecht-App/
├── config.yaml      # venue URLs, parser keys, logo URLs
├── schemas.py       # Event dataclass + JSON save/load
├── scraper.py       # Playwright fetch + general parser + site-specific wrappers
├── thumbnails.py    # Image downloader (event images + venue logo fallback)
├── main.py          # Entry point: scrape → download → save
├── app.py           # Streamlit viewer
├── data/
│   └── data.json    # Scraped events (created by main.py)
└── thumbnails/      # Downloaded images (created by main.py)
    └── logos/       # Venue logos used as fallback
```
