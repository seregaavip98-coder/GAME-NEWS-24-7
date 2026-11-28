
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


async def read_json(response):
    try:
        return await response.json(content_type=None)
    except Exception:
        body = await response.text()
        log.error("VK вернул не JSON: HTTP %s, %s",
                  response.status, body[:300])
        return {}


async def upload_photo(session, image_url):
    if not image_url:
        return None

    user_token = os.getenv("VK_USER_TOKEN", "").strip()

    if not user_token:
        log.error("VK_USER_TOKEN не настроен")
        return None

    timeout = aiohttp.ClientTimeout(total=50)

    try:
        # Скачиваем исходное изображение
        async with session.get(
            image_url,
            timeout=timeout,
            headers={"User-Agent": "Mozilla/5.0"}
        ) as response:
            response.raise_for_status()
            image_data = await response.read()

        if not image_data or len(image_data) > 15 * 1024 * 1024:
            log.warning("Изображение пустое или слишком большое")
            return None

        # Получаем адрес загрузки VK
        params = {
            "group_id": settings.vk_group_id,
            "access_token": user_token,
            "v": settings.vk_api_version,
        }

        async with session.post(
            API + "photos.getWallUploadServer",
            data=params,
            timeout=timeout
        ) as response:
            result = await read_json(response)

        if "error" in result or not result.get("response"):
            log.error("VK upload server error: %s", result)
            return None

        upload_url = result["response"].get("upload_url")

        if not upload_url:
            log.error("VK не вернул upload_url")
            return None

        # Отправляем изображение на сервер VK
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
            timeout=timeout,
            headers={"User-Agent": "Mozilla/5.0"}
        ) as response:
            uploaded = await read_json(response)

        if not all(
            uploaded.get(key)
            for key in ("photo", "server", "hash")
        ):
            log.error(
                "VK не принял фотографию: %s",
                uploaded
            )
            return None

        # Сохраняем фотографию в альбоме стены
        save_params = {
            "group_id": settings.vk_group_id,
            "photo": uploaded["photo"],
            "server": uploaded["server"],
            "hash": uploaded["hash"],
            "access_token": user_token,
            "v": settings.vk_api_version,
        }

        async with session.post(
            API + "photos.saveWallPhoto",
            data=save_params,
            timeout=timeout
        ) as response:
            saved = await read_json(response)

        if "error" in saved:
            log.error("VK save photo error: %s", saved["error"])
            return None

        photos = saved.get("response", [])

        if not photos:
            log.error("VK не вернул сохранённую фотографию")
            return None

        photo = photos[0]

        owner_id = photo.get("owner_id")
        photo_id = photo.get("id")

        if not owner_id or not photo_id:
            log.error("VK вернул некорректные данные фотографии")
            return None

        log.info("Фотография успешно загружена в VK")
        return f"photo{owner_id}_{photo_id}"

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
                result = await read_json(response)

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
