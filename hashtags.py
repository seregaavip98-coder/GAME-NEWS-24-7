def hashtags(category, title):
    t = title.lower()
    common = ["#Игры", "#НовостиИгр", "#Gaming"]
    tags = {
        "meme": ["#ИгровыеМемы", "#Мемы", "#GamingMemes"],
        "deals": ["#БесплатныеИгры", "#РаздачаИгр", "#GameDeals"],
        "esports": ["#Киберспорт", "#Esports", "#Турниры"],
        "news": ["#Гейминг", "#ИгровыеНовости"],
    }.get(category, [])
    if "gta" in t: tags += ["#GTA", "#GTA6"]
    if "counter" in t or "cs2" in t: tags += ["#CS2", "#CounterStrike2"]
    if "minecraft" in t: tags += ["#Minecraft"]
    if "dota" in t: tags += ["#Dota2"]
    if "pubg" in t: tags += ["#PUBG"]
    out = []
    for tag in tags + common:
        if tag not in out:
            out.append(tag)
    return " ".join(out[:7])
