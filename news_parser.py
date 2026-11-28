import asyncio, hashlib, logging, re
import feedparser
from urllib.parse import urlparse
from config import settings

log = logging.getLogger(__name__)

def clean_html(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", value).strip()

def classify(title, summary, url):
    s = f"{title} {summary} {url}".lower()
    if any(x in s for x in ("meme", "memes", "gamingmemes", "shitpost")):
        return "meme"
    if any(x in s for x in ("deal", "free game", "free-to-play", "giveaway", "бесплат")):
        return "deals"
    if any(x in s for x in ("esports", "esport", "tournament", "киберспорт", "tournament")):
        return "esports"
    return "news"

def make_guid(entry):
    raw = entry.get("id") or entry.get("link") or entry.get("title", "")
    return hashlib.sha256(raw.encode("utf-8", "ignore")).hexdigest()

async def fetch_feed(url):
    return await asyncio.to_thread(feedparser.parse, url, request_headers={"User-Agent": "GAME-NEWS-247/1.0 contact: admin"})

async def collect():
    items = []
    results = await asyncio.gather(*(fetch_feed(url) for url in settings.feeds), return_exceptions=True)
    for result in results:
        if isinstance(result, Exception):
            log.warning("Ошибка RSS: %s", result)
            continue
        for entry in getattr(result, "entries", [])[:20]:
            title = clean_html(entry.get("title", ""))
            link = entry.get("link", "")
            summary = clean_html(entry.get("summary", "") or entry.get("description", ""))
            if not title or not link or not link.startswith(("http://", "https://")):
                continue
            category = classify(title, summary, link)
            guid = make_guid(entry)
            image = ""
            media = entry.get("media_content") or entry.get("media_thumbnail") or []
            if media and isinstance(media, list):
                image = media[0].get("url", "")
            if not image:
                for enc in entry.get("enclosures", []):
                    if enc.get("type", "").startswith("image/"):
                        image = enc.get("href", "")
                        break
            items.append({
                "guid": guid, "title": title, "summary": summary[:450],
                "url": link, "category": category, "image": image,
                "published": entry.get("published", "")
            })
    # newest-ish entries first as feeds typically order newest first
    unique = {}
    for item in items:
        unique[item["guid"]] = item
    return list(unique.values())
