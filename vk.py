import logging
import aiohttp
from config import settings

log = logging.getLogger(__name__)
API = "https://api.vk.com/method/"

async def publish_vk(text: str):
    if not settings.vk_token or not settings.vk_group_id:
        log.warning("VK_TOKEN или VK_GROUP_ID не настроен — пропускаем VK")
        return False
    data = {
        "owner_id": -settings.vk_group_id,
        "from_group": 1,
        "message": text.replace("<b>", "").replace("</b>", "").replace("<i>", "").replace("</i>", ""),
        "access_token": settings.vk_token,
        "v": settings.vk_api_version,
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(API + "wall.post", data=data, timeout=30) as resp:
                result = await resp.json()
        if "error" in result:
            log.error("VK API error: %s", result["error"])
            return False
        return True
    except Exception:
        log.exception("VK publish failed")
        return False
