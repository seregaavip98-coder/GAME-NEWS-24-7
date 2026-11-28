
import asyncio
import logging
import random
import re
from collections import Counter

from config import settings
from database import reserve_post, save_post, stats, is_paused
from news_parser import collect
from ai_editor import format_post
from telegram import publish_telegram
from vk import publish_vk

log = logging.getLogger(__name__)

# Целевое соотношение: 70% мемов, 30% новостей
MEME_RATIO = 0.70


def normalize_title(title):
    title = (title or "").lower()
    title = re.sub(r"https?://\S+", "", title)
    title = re.sub(r"[^a-zа-яё0-9 ]", " ", title)
    return " ".join(title.split())


def is_similar(item, selected):
    title = normalize_title(item.get("title", ""))

    if not title:
        return False

    words = set(title.split())

    if len(words) < 3:
        return False

    for other in selected:
        other_title = normalize_title(other.get("title", ""))
        other_words = set(other_title.split())

        if not other_words:
            continue

        common = len(words & other_words)
        similarity = common / max(
            1, min(len(words), len(other_words))
        )

        if similarity >= 0.75:
            return True

    return False


def choose_items(items, count):
    # Не берём старые или без даты материалы,
    # если дата доступна в формате Unix timestamp
    memes = [
        item for item in items
        if item.get("category") == "meme"
    ]

    news = [
        item for item in items
        if item.get("category") != "meme"
    ]

    random.shuffle(memes)
    random.shuffle(news)

    selected = []
    meme_target = round(count * MEME_RATIO)

    # Сначала набираем мемы
    for item in memes:
        if len(selected) >= meme_target:
            break

        if not is_similar(item, selected):
            selected.append(item)

    # Затем новости
    for item in news:
        if len(selected) >= count:
            break

        if not is_similar(item, selected):
            selected.append(item)

    # Если мемов не хватило, добираем новостями
    if len(selected) < count:
        for item in items:
            if len(selected) >= count:
                break

            if item not in selected and not is_similar(item, selected):
                selected.append(item)

    return selected


async def publish_cycle(bot, force=False):
    if await is_paused() and not force:
        log.info("Публикации приостановлены")
        return 0

    current = await stats()

    if current["today"] >= settings.daily_limit and not force:
        log.info("Достигнут дневной лимит %s", settings.daily_limit)
        return 0

    items = await collect()

    # Отбираем материалы с защитой от похожих заголовков
    candidates = choose_items(
        items,
        max(settings.max_per_cycle * 5, 10)
    )

    count = 0

    for item in candidates:
        if count >= settings.max_per_cycle:
            break

        guid = item.get("guid")
        title = item.get("title", "")
        url = item.get("url", "")
        category = item.get("category", "news")

        if not guid or not url:
            continue

        reserved = await reserve_post(
            guid, title, url, category
        )

        if not reserved:
            log.info("Повтор пропущен: %s", title)
            continue

        tg_ok = False
        vk_ok = False

        try:
            text = await format_post(item)

            try:
                tg_ok = await publish_telegram(
                    bot, text, item.get("image", "")
                )
            except Exception:
                log.exception("Ошибка Telegram")

            try:
                vk_ok = await publish_vk(
                    text + "\n\n" + url,
                    item.get("image", "")
                )
            except Exception:
                log.exception("Ошибка VK")

            status = "published" if tg_ok or vk_ok else "failed"

            await save_post(
                guid, title, url, category,
                tg_ok, vk_ok, status
            )

            if tg_ok or vk_ok:
                count += 1
                log.info(
                    "Опубликовано: %s | Категория: %s",
                    title,
                    category
                )
            else:
                log.warning("Не удалось опубликовать: %s", title)

        except Exception:
            log.exception("Ошибка обработки новости: %s", title)

            await save_post(
                guid, title, url, category,
                False, False, "failed"
            )

    return count


async def run_scheduler(bot):
    log.info("Планировщик GAME NEWS 24/7 запущен")

    while True:
        try:
            await publish_cycle(bot)
        except Exception:
            log.exception("Ошибка цикла публикации")

        await asyncio.sleep(settings.interval_minutes * 60)
