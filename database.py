
import aiosqlite
from datetime import datetime, timezone
from config import settings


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
    """Атомарно резервирует новость до публикации."""
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute("BEGIN IMMEDIATE")

        cur = await db.execute(
            "SELECT 1 FROM posts WHERE guid=?",
            (guid,)
        )

        if await cur.fetchone():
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
            url,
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
            url,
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
