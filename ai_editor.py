
import asyncio
import html
import logging
import re

import aiohttp

from hashtags import hashtags

logger = logging.getLogger(__name__)

TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"


def needs_translation(text):
    if not text:
        return False

    # Если в тексте есть русские буквы — не переводим
    if re.search(r"[А-Яа-яЁё]", text):
        return False

    # Переводим только тексты с латинскими буквами
    return bool(re.search(r"[A-Za-z]", text))


async def translate_to_russian(text, session):
    text = (text or "").strip()

    if not text or not needs_translation(text):
        return text

    try:
        params = {
            "client": "gtx",
            "sl": "auto",
            "tl": "ru",
            "dt": "t",
            "q": text[:3000],
        }

        async with session.get(
            TRANSLATE_URL,
            params=params,
            timeout=aiohttp.ClientTimeout(total=20)
        ) as response:
            response.raise_for_status()
            data = await response.json(content_type=None)

        translated = "".join(
            part[0]
            for part in data[0]
            if part and part[0]
        )

        return translated.strip() or text

    except Exception as error:
        logger.warning("Ошибка перевода: %s", error)
        return text


async def format_post(item):
    title_original = item.get("title", "").strip()
    summary_original = item.get("summary", "").strip()

    combined = title_original

    if summary_original:
        combined += "\n\n" + summary_original

    async with aiohttp.ClientSession() as session:
        translated = await translate_to_russian(
            combined,
            session
        )

    parts = translated.split("\n\n", 1)

    title = parts[0].strip()

    summary = (
        parts[1].strip()
        if len(parts) > 1
        else ""
    )

    title = html.escape(title)
    summary = html.escape(summary)

    category = item.get("category", "news")

    labels = {
        "news": "📰 ИГРОВЫЕ НОВОСТИ",
        "meme": "😂 ИГРОВОЙ ЮМОР",
        "deals": "🎁 БЕСПЛАТНЫЕ ИГРЫ И РАЗДАЧИ",
        "esports": "🏆 КИБЕРСПОРТ",
    }

    body = (
        f"<b>{labels.get(category, '🎮 ИГРОВЫЕ НОВОСТИ')}</b>"
        f"\n\n<b>{title}</b>"
    )

    if summary and summary.lower() not in title.lower():
        body += f"\n\n{summary[:350]}"

    url = html.escape(item.get("url", ""), quote=True)

    if url:
        body += f"\n\nИсточник: {url}"

    body += f"\n\n{hashtags(category, title_original)}"

    return body
