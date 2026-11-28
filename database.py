
import aiosqlite
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

from config import settings


def normalize_title(title):
    title = (title or "").lower()
    title = re.sub(r"https?://\S+", "", title)
    title = re.sub(r"[^a-zа-яё0-9 ]", " ", title)
    return " ".join(title.split())


def normalize_url(url):
    try:
        parts = urlsplit((url or "").strip())

        return urlunsplit((
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path.rstrip("/"),
            "",
            ""
        ))
    except Exception:
        return (url or "").strip()


async def init_db():
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guid TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            source_url TEXT NOT NULL,
            category TEXT NOT NULL,
            created_at TEXT NOT NULL,
            telegram_ok INTEGER DEFAULT 0,
            vk_ok INTEGER DEFAULT 0,
            status TEXT DEFAULT 'new'
        )""")

        await db.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )""")

        await db.commit()


async def seen(guid):
    async with aiosqlite.connect(settings.db_path) as db:
        cur = await db.execute(
            "SELECT 1 FROM posts WHERE guid=?",
            (guid,)
        )
        return await cur.fetchone() is not None


async def reserve_post(guid, title, url, category):
    """Защищает от повторов по GUID, ссылке и заголовку."""

    normalized_url = normalize_url(url)
    normalized_title = normalize_title(title)

    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute("BEGIN IMMEDIATE")

        # Проверяем GUID и ссылку
        cur = await db.execute(
            "SELECT 1 FROM posts WHERE guid=? OR source_url=?",
            (guid, normalized_url)
        )

        if await cur.fetchone():
            await db.rollback()
            return False

        # Для новостей проверяем одинаковые заголовки.
        # Мемы не сравниваем по заголовкам:
        # у разных картинок могут быть одинаковые подписи.
        if category != "meme" and len(normalized_title) >= 15:
            cur = await db.execute("""
                SELECT title
                FROM posts
                WHERE category != 'meme'
            """)

            rows = await cur.fetchall()

            for row in rows:
                old_title = normalize_title(row[0])

                if old_title == normalized_title:
                    await db.rollback()
                    return False

        await db.execute("""
            INSERT INTO posts (
                guid, title, source_url, category,
                created_at, telegram_ok, vk_ok, status
            )
            VALUES (?, ?, ?, ?, ?, 0, 0, 'processing')
        """, (
            guid,
            title,
            normalized_url,
            category,
            datetime.now(timezone.utc).isoformat()
        ))

        await db.commit()
        return True


async def save_post(
    guid, title, url, category,
    tg_ok, vk_ok, status="published"
):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute("""
            INSERT INTO posts (
                guid, title, source_url, category,
                created_at, telegram_ok, vk_ok, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(guid) DO UPDATE SET
                telegram_ok=excluded.telegram_ok,
                vk_ok=excluded.vk_ok,
                status=excluded.status
        """, (
            guid,
            title,
            normalize_url(url),
            category,
            datetime.now(timezone.utc).isoformat(),
            int(tg_ok),
            int(vk_ok),
            status
        ))

        await db.commit()


async def stats():
    async with aiosqlite.connect(settings.db_path) as db:
        cur = await db.execute("""
            SELECT COUNT(*), SUM(telegram_ok), SUM(vk_ok)
            FROM posts
        """)
        row = await cur.fetchone()

        cur2 = await db.execute("""
            SELECT COUNT(*) FROM posts
            WHERE date(created_at)=date('now')
        """)
        today = (await cur2.fetchone())[0]

        return {
            "total": row[0] or 0,
            "telegram": row[1] or 0,
            "vk": row[2] or 0,
            "today": today
        }


async def is_paused():
    async with aiosqlite.connect(settings.db_path) as db:
        cur = await db.execute(
            "SELECT value FROM settings WHERE key='paused'"
        )
        row = await cur.fetchone()
        return row and row[0] == "1"


async def set_paused(value):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            "INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
            ("paused", "1" if value else "0")
        )
        await db.commit()
