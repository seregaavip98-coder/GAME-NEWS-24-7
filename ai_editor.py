
import asyncio
import html
import logging

import aiohttp

from hashtags import hashtags

logger = logging.getLogger(__name__)

TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"


async def translate_to_russian(text: str) -> str:
    """Бесплатный перевод текста на русский язык."""
    text = (text or "").strip()

    if not text:
        return ""

    try:
        timeout = aiohttp.ClientTimeout(total=15)

        async with aiohttp.ClientSession(timeout=timeout) as session:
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

    title, summary = await asyncio.gather(
        translate_to_russian(title_original),
        translate_to_russian(summary_original),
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
