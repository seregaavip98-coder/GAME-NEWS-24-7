import os
from dataclasses import dataclass

DEFAULT_FEEDS = [
    "https://www.pcgamer.com/rss/",
    "https://www.gamespot.com/feeds/news/",
    "https://www.ign.com/articles.rss",
    "https://store.steampowered.com/feeds/news.xml",
    "https://www.reddit.com/r/gaming/.rss",
    "https://www.reddit.com/r/gamingmemes/.rss",
    "https://www.reddit.com/r/GameDeals/.rss",
]

def env_bool(name, default=False):
    return os.getenv(name, str(default)).lower() in ("1", "true", "yes", "on")

@dataclass
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "").strip()
    telegram_channel: str = os.getenv("TELEGRAM_CHANNEL", "@game_news247").strip()
    admin_id: int = int(os.getenv("ADMIN_ID", "0") or 0)
    vk_token: str = os.getenv("VK_TOKEN", "").strip()
    vk_group_id: int = int(os.getenv("VK_GROUP_ID", "243496953") or 0)
    vk_api_version: str = os.getenv("VK_API_VERSION", "5.199")
    interval_minutes: int = max(5, int(os.getenv("INTERVAL_MINUTES", "20")))
    daily_limit: int = max(1, int(os.getenv("DAILY_LIMIT", "20")))
    max_per_cycle: int = max(1, int(os.getenv("MAX_PER_CYCLE", "1")))
    db_path: str = os.getenv("DB_PATH", "game_news.sqlite3")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    feeds: tuple = tuple(x.strip() for x in os.getenv("RSS_FEEDS", "").splitlines() if x.strip()) or tuple(DEFAULT_FEEDS)

settings = Settings()
