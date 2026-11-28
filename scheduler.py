import asyncio
import logging

from config import settings
from database import reserve_post, save_post, stats, is_paused
from news_parser import collect
from ai_editor import format_post
from telegram import publish_telegram
from vk import publish_vk

log = logging.getLogger(__name__)


async def publish_cycle(bot, force=False):
    if await is_paused() and not force:
        log.info("Публикации приостановлены")
        return 0

    current = await stats()

    if current["today"] >= settings.daily_limit and not force:
        log.info("Достигнут дневной лимит %s", settings.daily_limit)
        return 0

    items = await collect()
    count = 0

    for item in items:
        if count >= settings.max_per_cycle:
            break

        guid = item.get("guid")
        title = item.get("title", "")
        url = item.get("url", "")
        category = item.get("category", "news")

        if not guid:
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
                    text + "\n\n" + url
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
                log.info("Опубликовано: %s", title)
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
