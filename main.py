from schemas import DEFAULT_DATA_FILE, save_events
from scraper import load_logo_map, scrape_all
from thumbnails import download_all


def main():
    print("=== Scraping events ===")
    events = scrape_all()

    if not events:
        print("No events found — check the selectors in scraper.py.")
        return

    print(f"\n=== Downloading thumbnails ===")
    logo_map = load_logo_map()
    events = download_all(events, logo_map=logo_map)

    print(f"\n=== Saving data ===")
    save_events(events, DEFAULT_DATA_FILE)


if __name__ == "__main__":
    main()
