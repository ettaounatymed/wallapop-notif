#!/usr/bin/env python3
"""
Wallapop -> Telegram alert bot
Checks Wallapop for new iPhone listings around Malaga and sends each new
one to your Telegram chat.

Setup (once):
  pip install requests
  Fill in TELEGRAM_TOKEN and TELEGRAM_CHAT_ID below (or set them as
  environment variables with the same names).

Run:
  python3 wallapop_iphone_bot.py          # runs forever, checks every few minutes
  python3 wallapop_iphone_bot.py --once   # one check, then exit (for cron)
"""

import json
import math
import os
import unicodedata
import sys
import time
from pathlib import Path

import requests

# ----------------------------------------------------------------------------
# SETTINGS - change these to match what you look for
# ----------------------------------------------------------------------------
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "9133308565:AAHuJex472MLNIP9RDEzqelgcmtpLicGD3o")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "-5564013095")

KEYWORDS = ["iphone", "macbook air m4"]  # search for listings containing any of these words
LATITUDE = 36.7213            # Malaga centre
LONGITUDE = -4.4214
DISTANCE_KM = 15              # search radius around Malaga
# Only alert for listings in these cities (accents and capital letters don't matter).
# Add nearby towns if you want them, e.g. "torremolinos", "rincon de la victoria".
ALLOWED_CITIES = ["malaga", "torremolinos", "rincon de la victoria"]
CATEGORY_ID = "16000"         # "Moviles y telefonia" - set to "" to search all categories

MIN_PRICE = 50                # ignore listings cheaper than this (often cases/fakes)
MAX_PRICE = 1800              # ignore listings more expensive than this
# Skip listings whose title contains any of these words (accessories, broken, etc.)
EXCLUDE_WORDS = ["funda", "carcasa", "cargador", "cable", "protector", "cristal",
                 "caja vacia", "piezas", "pantalla rota", "bloqueado", "icloud"]
# Optional: only alert if the title contains one of these (e.g. ["13", "14", "15"]).
# Leave empty to get all iPhones.
REQUIRED_WORDS = []

CHECK_EVERY_SECONDS = 180     # how often to check (3 minutes; don't go much lower)
STATE_FILE = Path(__file__).with_name("seen_items.json")
# ----------------------------------------------------------------------------

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-ES,es;q=0.9",
    "Origin": "https://es.wallapop.com",
    "Referer": "https://es.wallapop.com/",
    "X-Platform": "web",      # Wallapop rejects requests without this header
    "X-DeviceOS": "0",
}


def fetch_listings():
    """Return a list of the newest listings from Wallapop's search API."""
    params = {
        "keywords": KEYWORDS,
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        # Wallapop has used both names for the radius; send both.
        "distance": DISTANCE_KM * 1000,          # meters
        "distance_in_km": DISTANCE_KM,
        "order_by": "newest",
        "source": "search_box",
        "min_sale_price": MIN_PRICE,
        "max_sale_price": MAX_PRICE,
    }
    if CATEGORY_ID:
        params["category_ids"] = CATEGORY_ID

    # Wallapop has changed endpoints over time; try the current one first.
    endpoints = [
        "https://api.wallapop.com/api/v3/search",
        "https://api.wallapop.com/api/v3/general/search",
    ]
    last_error = None
    for url in endpoints:
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=20)
            if r.status_code != 200:
                last_error = f"{url} -> HTTP {r.status_code}"
                continue
            items = extract_items(r.json())
            if items is not None:
                return items
            last_error = f"{url} -> unexpected response format"
        except Exception as e:  # network error, bad JSON...
            last_error = f"{url} -> {e}"
    raise RuntimeError(last_error)


def extract_items(data):
    """Find the list of items inside the JSON, whatever the response layout."""
    if isinstance(data, dict):
        # Current layout: data -> section -> payload -> items
        try:
            return data["data"]["section"]["payload"]["items"]
        except (KeyError, TypeError):
            pass
        # Older layout
        if "search_objects" in data:
            return data["search_objects"]
    return None


def normalise(item):
    """Pick out the fields we need from one raw listing."""
    price = item.get("price")
    if isinstance(price, dict):
        amount, currency = price.get("amount"), price.get("currency", "EUR")
    else:
        amount, currency = price, item.get("currency", "EUR")

    slug = item.get("web_slug") or item.get("id")
    location = item.get("location") or {}
    images = item.get("images") or []
    image = None
    if images:
        urls = images[0].get("urls") or {}
        image = urls.get("medium") or urls.get("big") or urls.get("small") \
            or images[0].get("medium") or images[0].get("original")

    return {
        "id": str(item.get("id")),
        "title": item.get("title", "").strip(),
        "price": amount,
        "currency": currency,
        "city": location.get("city", ""),
        "lat": location.get("latitude"),
        "lon": location.get("longitude"),
        "url": f"https://es.wallapop.com/item/{slug}",
        "image": image,
        "reserved": (item.get("reserved") or {}).get("flag", False)
                    if isinstance(item.get("reserved"), dict) else bool(item.get("reserved")),
    }


def plain(s):
    """Lowercase and remove accents: 'Málaga' -> 'malaga'."""
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()


def distance_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(a))


def in_area(it):
    """True if the listing is in one of ALLOWED_CITIES (or within the radius)."""
    city = plain(it["city"])
    if city:
        # exact match, so "malaga" does not also match "Velez-Malaga"
        return city in {plain(c) for c in ALLOWED_CITIES}
    # No city given: fall back to the listing's coordinates, if any.
    try:
        return distance_km(LATITUDE, LONGITUDE, float(it["lat"]), float(it["lon"])) <= DISTANCE_KM
    except (TypeError, ValueError):
        return False


def passes_filters(it):
    if not in_area(it):
        return False
    title = it["title"].lower()
    if any(w in title for w in EXCLUDE_WORDS):
        return False
    if REQUIRED_WORDS and not any(w.lower() in title for w in REQUIRED_WORDS):
        return False
    if "iphone" not in title:
        return False
    try:
        p = float(it["price"])
        if p < MIN_PRICE or p > MAX_PRICE:
            return False
    except (TypeError, ValueError):
        pass
    return not it["reserved"]


def send_telegram(it):
    text = (f"📱 <b>{escape(it['title'])}</b>\n"
            f"💶 {it['price']} {it['currency']}\n"
            f"📍 {escape(it['city'])}\n"
            f"{it['url']}")
    base = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"
    if it["image"]:
        r = requests.post(f"{base}/sendPhoto", timeout=20, data={
            "chat_id": TELEGRAM_CHAT_ID, "photo": it["image"],
            "caption": text, "parse_mode": "HTML"})
        if r.ok:
            return
    requests.post(f"{base}/sendMessage", timeout=20, data={
        "chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML"}).raise_for_status()


def escape(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def load_seen():
    try:
        return set(json.loads(STATE_FILE.read_text()))
    except Exception:
        return None  # first run


def save_seen(seen):
    # keep only the most recent few thousand ids so the file stays small
    STATE_FILE.write_text(json.dumps(list(seen)[-5000:]))


def check_once():
    seen = load_seen()
    first_run = seen is None
    seen = seen or set()

    listings = [normalise(x) for x in fetch_listings()]
    new = [it for it in listings if it["id"] not in seen]

    if first_run:
        # Don't flood you with everything that's already online:
        # remember current listings and only alert on new ones from now on.
        print(f"First run: remembering {len(listings)} existing listings, no alerts sent.")
        seen.update(it["id"] for it in listings)
        save_seen(seen)
        return

    sent = 0
    for it in reversed(new):  # oldest first, so Telegram shows them in order
        seen.add(it["id"])
        if passes_filters(it):
            try:
                send_telegram(it)
                sent += 1
                time.sleep(1)  # be gentle with Telegram
            except Exception as e:
                print("Telegram error:", e)
    save_seen(seen)
    print(time.strftime("%H:%M:%S"), f"checked {len(listings)} listings, "
          f"{len(new)} new, {sent} sent to Telegram")


def main():
    if "PUT_YOUR" in TELEGRAM_TOKEN or "PUT_YOUR" in TELEGRAM_CHAT_ID:
        sys.exit("Please set TELEGRAM_TOKEN and TELEGRAM_CHAT_ID first (see top of file).")

    if "--test" in sys.argv:
        send_telegram({"title": "Test: the bot works!", "price": 0, "currency": "EUR",
                       "city": "Malaga", "url": "https://es.wallapop.com", "image": None})
        print("Test message sent.")
        return

    if "--once" in sys.argv:
        check_once()
        return

    print("Watching Wallapop... press Ctrl+C to stop.")
    while True:
        try:
            check_once()
        except Exception as e:
            print(time.strftime("%H:%M:%S"), "Error:", e)
        time.sleep(CHECK_EVERY_SECONDS)


if __name__ == "__main__":
    main()