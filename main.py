from schemas import DEFAULT_DATA_FILE, save_events
from scraper import scrape_all
from thumbnails import download_all


def main():
    print("=== Scraping events ===")
    events = scrape_all()

    if not events:
        print("No events found — check the selectors in scraper.py.")
        return

    print(f"\n=== Downloading thumbnails ===")
    events = download_all(events)

    print(f"\n=== Saving data ===")
    save_events(events, DEFAULT_DATA_FILE)


if __name__ == "__main__":
    main()
