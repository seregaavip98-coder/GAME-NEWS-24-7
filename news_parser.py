
import asyncio
import hashlib
import logging
import re
from html.parser import HTMLParser
from urllib.parse import urljoin

import aiohttp
import feedparser

from config import settings

log = logging.getLogger(__name__)


class ImageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.image = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag == "meta":
            key = (
                attrs.get("property", "")
                or attrs.get("name", "")
            ).lower()

            if key in ("og:image", "twitter:image"):
                self.image = attrs.get("content", "")

        if tag == "img" and not self.image:
            self.image = (
                attrs.get("src", "")
                or attrs.get("data-src", "")
            )


def clean_html(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", value).strip()


def classify(title, summary, url):
    s = f"{title} {summary} {url}".lower()

    if any(x in s for x in ("meme", "memes", "gamingmemes", "shitpost")):
        return "meme"
    if any(x in s for x in ("deal", "free game", "giveaway", "бесплат")):
        return "deals"
    if any(x in s for x in ("esports", "esport", "tournament", "киберспорт")):
        return "esports"

    return "news"


def make_guid(entry):
    raw = entry.get("id") or entry.get("link") or entry.get("title", "")
    return hashlib.sha256(raw.encode("utf-8", "ignore")).hexdigest()


def find_image(entry, article_url):
    media = entry.get("media_content") or []
    if isinstance(media, dict):
        media = [media]

    for item in media:
        url = item.get("url") or item.get("href")
        if url:
            return urljoin(article_url, url)

    thumbnails = entry.get("media_thumbnail") or []
    if isinstance(thumbnails, dict):
        thumbnails = [thumbnails]

    for item in thumbnails:
        url = item.get("url")
        if url:
            return urljoin(article_url, url)

    for enc in entry.get("enclosures", []):
        if enc.get("type", "").startswith("image/"):
            return urljoin(article_url, enc.get("href", ""))

    for link in entry.get("links", []):
        if link.get("type", "").startswith("image/"):
            return urljoin(article_url, link.get("href", ""))

    blocks = entry.get("content", [])
    raw = " ".join(
        block.get("value", "") for block in blocks
    )

    raw += " " + entry.get("summary", "")
    raw += " " + entry.get("description", "")

    parser = ImageParser()
    parser.feed(raw)

    if parser.image:
        return urljoin(article_url, parser.image)

    return ""


async def find_page_image(session, url):
    if not url:
        return ""

    try:
        async with session.get(
            url,
            timeout=aiohttp.ClientTimeout(total=12),
            headers={"User-Agent": "Mozilla/5.0"},
            allow_redirects=True
        ) as response:
            if response.status != 200:
                return ""

            content_type = response.headers.get("Content-Type", "")
            if "html" not in content_type:
                return ""

            html_text = await response.text(errors="ignore")

        parser = ImageParser()
        parser.feed(html_text)

        if parser.image:
            return urljoin(url, parser.image)

    except Exception as error:
        log.warning("Не удалось найти фото страницы: %s", error)

    return ""


async def fetch_feed(url):
    return await asyncio.to_thread(
        feedparser.parse,
        url,
        request_headers={
            "User-Agent": "GAME-NEWS-247/1.0"
        }
    )


async def collect():
    items = []

    results = await asyncio.gather(
        *(fetch_feed(url) for url in settings.feeds),
        return_exceptions=True
    )

    for result in results:
        if isinstance(result, Exception):
            log.warning("Ошибка RSS: %s", result)
            continue

        for entry in getattr(result, "entries", [])[:20]:
            title = clean_html(entry.get("title", ""))
            link = entry.get("link", "")

            if not title or not link:
                continue

            if not link.startswith(("http://", "https://")):
                continue

            summary = clean_html(
                entry.get("summary", "")
                or entry.get("description", "")
            )

            items.append({
                "guid": make_guid(entry),
                "title": title,
                "summary": summary[:450],
                "url": link,
                "category": classify(title, summary, link),
                "image": find_image(entry, link),
                "published": entry.get("published", "")
            })

    unique = {}
    for item in items:
        unique[item["guid"]] = item

    items = list(unique.values())

    # Ищем изображения непосредственно на страницах новостей
    async with aiohttp.ClientSession() as session:
        tasks = []

        for item in items[:8]:
            if not item["image"]:
                tasks.append(
                    find_page_image(session, item["url"])
                )
            else:
                tasks.append(asyncio.sleep(0, result=item["image"]))

        images = await asyncio.gather(*tasks)

    for item, image in zip(items[:8], images):
        item["image"] = image
        log.info(
            "Фото найдено: %s",
            "ДА" if image else "НЕТ"
        )

    return items
