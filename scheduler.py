
import asyncio
import logging

from config import settings
from database import seen, save_post, stats, is_paused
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

        if not guid:
            log.warning("Пропущена новость без GUID")
            continue

        if await seen(guid):
            log.info("Повтор новости пропущен: %s", item.get("title"))
            continue

        text = await format_post(item)

        tg_ok = False
        vk_ok = False

        try:
            tg_ok = await publish_telegram(
                bot,
                text,
                item.get("image", "")
            )
        except Exception:
            log.exception("Ошибка публикации в Telegram")

        try:
            vk_ok = await publish_vk(
                text + "\n\n" + item.get("url", "")
            )
        except Exception:
            log.exception("Ошибка публикации ВКонтакте")

        status = "published" if tg_ok or vk_ok else "failed"

        await save_post(
            guid,
            item["title"],
            item["url"],
            item["category"],
            tg_ok,
            vk_ok,
            status
        )

        if tg_ok or vk_ok:
            count += 1
            log.info(
                "Опубликовано: %s (TG=%s VK=%s)",
                item["title"],
                tg_ok,
                vk_ok
            )
        else:
            log.warning(
                "Не удалось опубликовать: %s",
                item["title"]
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
