
import asyncio
import hashlib
import logging
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from html import unescape
from urllib.parse import urljoin, urlsplit, urlunsplit

import aiohttp
import feedparser

from config import settings

log = logging.getLogger(__name__)

VK_API = "https://api.vk.com/method/"
MAX_AGE_HOURS = 48

# Источники игровых новостей
VK_COMMUNITIES = [
    "igm",
    "igromania",
    "steamvk",
    "muxakepvideo",
]

# Отдельные источники игровых мемов
VK_MEME_COMMUNITIES = [
    "maneqen",
]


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
    return re.sub(r"\s+", " ", unescape(value)).strip()


def normalize_url(url):
    try:
        parts = urlsplit(url.strip())

        return urlunsplit((
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path.rstrip("/"),
            "",
            ""
        ))
    except Exception:
        return (url or "").strip()


def is_recent(value):
    if value is None or value == "":
        return False

    try:
        if isinstance(value, (int, float)):
            timestamp = float(value)

        else:
            raw = str(value).strip()

            if raw.isdigit():
                timestamp = float(raw)
            else:
                try:
                    date = parsedate_to_datetime(raw)
                except Exception:
                    date = datetime.fromisoformat(
                        raw.replace("Z", "+00:00")
                    )

                if date.tzinfo is None:
                    date = date.replace(tzinfo=timezone.utc)

                timestamp = date.timestamp()

        age = time.time() - timestamp

        return 0 <= age <= MAX_AGE_HOURS * 3600

    except Exception:
        return False


def classify(title, summary, url):
    s = f"{title} {summary} {url}".lower()

    meme_words = (
        "мем", "мемы", "прикол", "приколы",
        "юмор", "смешно", "ржака", "угар",
        "gamingmemes", "shitpost"
    )

    if any(x in s for x in meme_words):
        return "meme"

    if any(x in s for x in (
        "deal", "free game", "giveaway",
        "бесплат", "раздача", "скидка"
    )):
        return "deals"

    if any(x in s for x in (
        "esports", "esport", "tournament",
        "киберспорт", "турнир"
    )):
        return "esports"

    return "news"


def make_guid(value):
    return hashlib.sha256(
        str(value).encode("utf-8", "ignore")
    ).hexdigest()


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

            if "html" not in response.headers.get(
                "Content-Type", ""
            ):
                return ""

            html_text = await response.text(errors="ignore")

        parser = ImageParser()
        parser.feed(html_text)

        if parser.image:
            return urljoin(url, parser.image)

    except Exception as error:
        log.warning(
            "Ошибка поиска фото страницы: %s",
            error
        )

    return ""


async def fetch_feed(url):
    return await asyncio.to_thread(
        feedparser.parse,
        url,
        request_headers={
            "User-Agent": "GAME-NEWS-247/1.0"
        }
    )


async def vk_request(session, method, params):
    token = __import__("os").getenv(
        "VK_USER_TOKEN", ""
    ).strip()

    if not token:
        log.warning("VK_USER_TOKEN не настроен")
        return {}

    data = dict(params)
    data["access_token"] = token
    data["v"] = settings.vk_api_version

    try:
        async with session.get(
            VK_API + method,
            params=data,
            timeout=aiohttp.ClientTimeout(total=20)
        ) as response:

            result = await response.json()

        if "error" in result:
            error = result["error"]

            log.warning(
                "VK %s: %s",
                method,
                error.get("error_msg", "ошибка API")
            )

            return {}

        return result.get("response", {})

    except Exception:
        log.exception("Ошибка запроса VK")
        return {}


async def resolve_vk_group(session, screen_name):
    result = await vk_request(
        session,
        "utils.resolveScreenName",
        {"screen_name": screen_name}
    )

    if result.get("type") == "group":
        return int(result["object_id"])

    log.warning(
        "VK сообщество не найдено: %s",
        screen_name
    )

    return None


def vk_photo_url(post):
    best = ""
    best_size = 0

    for attachment in post.get("attachments", []):
        if attachment.get("type") != "photo":
            continue

        photo = attachment.get("photo", {})

        for size in photo.get("sizes", []):
            url = size.get("url", "")

            area = (
                int(size.get("width", 0))
                * int(size.get("height", 0))
            )

            if url and area > best_size:
                best = url
                best_size = area

    return best


async def fetch_vk_community(session, screen_name):
    group_id = await resolve_vk_group(
        session,
        screen_name
    )

    if not group_id:
        return []

    result = await vk_request(
        session,
        "wall.get",
        {
            "owner_id": -group_id,
            "count": 30,
            "filter": "owner"
        }
    )

    posts = []

    for post in result.get("items", []):

        if post.get("is_pinned"):
            continue

        published = post.get("date", 0)

        if not is_recent(published):
            continue

        post_id = post.get("id")
        owner_id = post.get("owner_id")

        if not post_id or not owner_id:
            continue

        text = clean_html(post.get("text", ""))
        image = vk_photo_url(post)

        is_meme_source = (
            screen_name in VK_MEME_COMMUNITIES
        )

        # В мемный раздел берём только публикации с фото
        if is_meme_source and not image:
            continue

        if not text and not image:
            continue

        url = (
            f"https://vk.com/wall"
            f"{owner_id}_{post_id}"
        )

        category = (
            "meme"
            if is_meme_source
            else classify(text, "", url)
        )

        posts.append({
            "guid": make_guid(url),
            "title": text[:180] or "Игровая публикация",
            "summary": text[:450],
            "url": url,
            "category": category,
            "image": image,
            "published": str(published),
            "source": screen_name
        })

    log.info(
        "VK %s: свежих публикаций %s",
        screen_name,
        len(posts)
    )

    return posts


async def collect():
    items = []

    async with aiohttp.ClientSession() as session:

        # Собираем RSS
        results = await asyncio.gather(
            *(
                fetch_feed(url)
                for url in settings.feeds
            ),
            return_exceptions=True
        )

        for result in results:

            if isinstance(result, Exception):
                log.warning("Ошибка RSS: %s", result)
                continue

            for entry in getattr(
                result, "entries", []
            )[:30]:

                title = clean_html(
                    entry.get("title", "")
                )

                link = entry.get("link", "")

                if not title or not link:
                    continue

                if not link.startswith(
                    ("http://", "https://")
                ):
                    continue

                published = (
                    entry.get("published_parsed")
                    or entry.get("updated_parsed")
                )

                if published:
                    published = time.mktime(published)
                else:
                    published = (
                        entry.get("published")
                        or entry.get("updated")
                        or ""
                    )

                if not is_recent(published):
                    continue

                summary = clean_html(
                    entry.get("summary", "")
                    or entry.get("description", "")
                )

                items.append({
                    "guid": make_guid(
                        normalize_url(link)
                    ),
                    "title": title,
                    "summary": summary[:450],
                    "url": link,
                    "category": classify(
                        title,
                        summary,
                        link
                    ),
                    "image": find_image(entry, link),
                    "published": str(published),
                    "source": "RSS"
                })

        # Собираем обычные игровые сообщества и мемные
        all_communities = (
            VK_COMMUNITIES + VK_MEME_COMMUNITIES
        )

        vk_results = await asyncio.gather(
            *(
                fetch_vk_community(session, name)
                for name in all_communities
            ),
            return_exceptions=True
        )

        for result in vk_results:

            if isinstance(result, Exception):
                log.warning(
                    "Ошибка VK-источника: %s",
                    result
                )
                continue

            items.extend(result)

        # Удаляем одинаковые ссылки
        unique = {}

        for item in items:
            key = normalize_url(item["url"])

            if key not in unique:
                unique[key] = item

        items = list(unique.values())

        # Ищем фотографии для RSS-новостей
        tasks = []

        for item in items[:15]:

            if not item["image"]:
                tasks.append(
                    find_page_image(
                        session,
                        item["url"]
                    )
                )
            else:
                tasks.append(
                    asyncio.sleep(
                        0,
                        result=item["image"]
                    )
                )

        images = await asyncio.gather(*tasks)

        for item, image in zip(items[:15], images):
            item["image"] = image

            log.info(
                "Источник: %s | Категория: %s | Фото: %s",
                item.get("source", ""),
                item.get("category", ""),
                "ДА" if image else "НЕТ"
            )

    memes = sum(
        1 for item in items
        if item.get("category") == "meme"
    )

    news = len(items) - memes

    log.info(
        "Сбор завершён: всего %s | мемы %s | новости %s",
        len(items),
        memes,
        news
    )

    return items
