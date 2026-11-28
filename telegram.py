import logging
from aiogram import Bot
from config import settings

log = logging.getLogger(__name__)

async def publish_telegram(bot: Bot, text: str, image_url: str = ""):
    try:
        if image_url and image_url.startswith(("https://", "http://")):
            await bot.send_photo(settings.telegram_channel, photo=image_url, caption=text[:1024])
        else:
            await bot.send_message(settings.telegram_channel, text, disable_web_page_preview=False)
        return True
    except Exception:
        log.exception("Telegram publish failed")
        return False
