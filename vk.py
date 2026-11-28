import logging
import aiohttp
from html import unescape
import os

from config import settings

log = logging.getLogger(__name__)

API = "https://api.vk.com/method/"


def clean_text(text):
    return (
        unescape(text)
        .replace("<b>", "")
        .replace("</b>", "")
        .replace("<i>", "")
        .replace("</i>", "")
    )


async def upload_photo(session, image_url):
    """Скачивает изображение и загружает его в VK."""

    if not image_url:
        return None

    try:
        timeout = aiohttp.ClientTimeout(total=40)

        async with session.get(
            image_url,
            timeout=timeout
        ) as response:
            response.raise_for_status()
            image_data = await response.read()

        if not image_data or len(image_data) > 15 * 1024 * 1024:
            log.warning("Изображение пустое или слишком большое")
            return None
        log.info("VK_USER_TOKEN загружен: %s", bool(os.getenv("VK_USER_TOKEN")))
        log.info("VK_USER_TOKEN начинается с: %s", os.getenv("VK_USER_TOKEN", "")[:5])
        params = {
    "group_id": settings.vk_group_id,
    "access_token": os.getenv("VK_USER_TOKEN", ""),
    "v": settings.vk_api_version,
}

        async with session.post(
            API + "photos.getWallUploadServer",
            data=params
        ) as response:
            result = await response.json()

        if "error" in result:
            log.error("VK upload server error: %s", result["error"])
            return None

        upload_url = result["response"]["upload_url"]

        form = aiohttp.FormData()
        form.add_field(
            "photo",
            image_data,
            filename="game_news.jpg",
            content_type="image/jpeg"
        )

        async with session.post(
            upload_url,
            data=form,
            timeout=timeout
        ) as response:
            uploaded = await response.json()

        if "photo" not in uploaded:
            log.error("VK photo upload failed: %s", uploaded)
            return None

        save_params = {
    "group_id": settings.vk_group_id,
    "photo": uploaded["photo"],
    "server": uploaded["server"],
    "hash": uploaded["hash"],
    "access_token": os.getenv("VK_USER_TOKEN", ""),
    "v": settings.vk_api_version,
}

        async with session.post(
            API + "photos.saveWallPhoto",
            data=save_params
        ) as response:
            saved = await response.json()

        if "error" in saved:
            log.error("VK save photo error: %s", saved["error"])
            return None

        photo = saved["response"][0]

        return f"photo{photo['owner_id']}_{photo['id']}"

    except Exception:
        log.exception("Ошибка загрузки фотографии в VK")
        return None


async def publish_vk(text: str, image_url: str = ""):
    if not settings.vk_token or not settings.vk_group_id:
        log.warning("VK_TOKEN или VK_GROUP_ID не настроен")
        return False

    try:
        async with aiohttp.ClientSession() as session:

            attachment = await upload_photo(session, image_url)

            data = {
                "owner_id": -settings.vk_group_id,
                "from_group": 1,
                "message": clean_text(text),
                "access_token": settings.vk_token,
                "v": settings.vk_api_version,
            }

            if attachment:
                data["attachments"] = attachment
            elif image_url:
                log.warning("Фото не загрузилось, публикуем без него")

            async with session.post(
                API + "wall.post",
                data=data,
                timeout=30
            ) as response:
                result = await response.json()

        if "error" in result:
            log.error("VK API error: %s", result["error"])
            return False

        log.info(
            "VK публикация успешна. Фото: %s",
            bool(attachment)
        )

        return True

    except Exception:
        log.exception("VK publish failed")
        return False
