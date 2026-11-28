from html import escape
from hashtags import hashtags

def format_post(item):
    title = escape(item["title"])
    summary = escape(item.get("summary", "").strip())
    category = item["category"]
    labels = {"news": "📰 ИГРОВЫЕ НОВОСТИ", "meme": "😂 ИГРОВОЙ ЮМОР",
              "deals": "🎁 БЕСПЛАТНЫЕ ИГРЫ И РАЗДАЧИ", "esports": "🏆 КИБЕРСПОРТ"}
    body = f"<b>{labels.get(category, '🎮 GAME NEWS')}</b>\n\n<b>{title}</b>"
    if summary and summary.lower() not in item["title"].lower():
        body += f"\n\n{summary[:350]}"
    body += f"\n\nИсточник: {escape(item['url'])}\n\n{hashtags(category, item['title'])}"
    return body
