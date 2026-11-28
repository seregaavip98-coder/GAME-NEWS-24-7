from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message
from config import settings
from database import stats, set_paused, is_paused
from scheduler import publish_cycle

router = Router()

def allowed(message: Message):
    return settings.admin_id == 0 or message.from_user.id == settings.admin_id

@router.message(Command("start"))
async def start(message: Message):
    if not allowed(message): return
    await message.answer(
        "🎮 <b>GAME NEWS 24/7</b>\n\n"
        "Автопоиск и публикации включены.\n"
        "Команды: /stats /pause /resume /post /settings"
    )

@router.message(Command("stats"))
async def show_stats(message: Message):
    if not allowed(message): return
    s = await stats()
    await message.answer(
        f"📊 <b>Статистика GAME NEWS 24/7</b>\n"
        f"Всего материалов: {s['total']}\n"
        f"Сегодня: {s['today']}\n"
        f"Успешно в Telegram: {s['telegram']}\n"
        f"Успешно в VK: {s['vk']}"
    )

@router.message(Command("pause"))
async def pause(message: Message):
    if not allowed(message): return
    await set_paused(True)
    await message.answer("⏸ Публикации приостановлены. Поиск возобновится после /resume.")

@router.message(Command("resume"))
async def resume(message: Message):
    if not allowed(message): return
    await set_paused(False)
    await message.answer("▶️ Публикации возобновлены.")

@router.message(Command("post"))
async def post_now(message: Message):
    if not allowed(message): return
    await message.answer("🔎 Запускаю поиск и публикацию...")
    count = await publish_cycle(message.bot, force=True)
    await message.answer(f"Готово. Опубликовано материалов: {count}")

@router.message(Command("settings"))
async def settings_cmd(message: Message):
    if not allowed(message): return
    state = "приостановлены" if await is_paused() else "активны"
    await message.answer(
        f"⚙️ Интервал: {settings.interval_minutes} минут\n"
        f"Лимит: {settings.daily_limit} постов в сутки\n"
        f"Максимум за цикл: {settings.max_per_cycle}\n"
        f"Статус: {state}\n"
        f"Telegram: {settings.telegram_channel}\n"
        f"VK ID: {settings.vk_group_id}"
    )
