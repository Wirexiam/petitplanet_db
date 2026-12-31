"""Правила поиска упоминаний. Идентификаторы категорий стабильны для экспорта."""

import re

STATUSES = {
    "fact": "Подтверждено данными",
    "mention": "Обнаружено упоминание",
    "hypothesis": "Гипотеза",
    "verify": "Требует проверки в игре",
}
PERSONA = ("InsectFight", "Gem", "Quiz", "Jellyfish", "Qte", "Dispatch")
TREE = {
    "people": (
        "Жители и отношения",
        {
            "npc": ("Жители и NPC", "npc|neighbor|villager|persona|passerby"),
            "bond": (
                "Дружба и близость",
                "friendship|intimacy|relationship|affection|hangout",
            ),
        },
    ),
    "sea": (
        "Рыбалка и море",
        {
            "fishing": ("Ловля рыбы", "fishing|angling|fishrod|fisher(?!y)"),
            "aquatic": (
                "Обитатели и аквариумы",
                "(?<!babel)(?<!jelly)fish(?!ing)|jellyfish|lobster|aquarium|seashell|beachcombing",
            ),
        },
    ),
    "bugs": (
        "Насекомые",
        {
            "insect": (
                "Насекомые и ловля",
                "insect(?!or)|beetle|butterfly|cricket|catchbug",
            ),
            "fight": (
                "Бои насекомых",
                "insectfight|npcinsectdirectionscore|insectmove|bugfight",
            ),
        },
    ),
    "fauna": (
        "Животные",
        {
            "wild": (
                "Фауна",
                "animal|wildlife|petcat|bird(?!view)|lobster|jellyfish|penguin|squirrel|rabbit|critter",
            )
        },
    ),
    "garden": (
        "Растения и сад",
        {
            "plants": (
                "Растения и цветы",
                "plant(?!form)|flower|fruit|shaketree|treegrow",
            ),
            "farm": (
                "Садоводство",
                "gardening|crop|farming|seedling|waterpot|plantseed",
            ),
        },
    ),
    "food": (
        "Кулинария",
        {
            "cook": (
                "Готовка и ингредиенты",
                "cook(?!ie)|kitchen|baking|ingredient|food",
            )
        },
    ),
    "making": (
        "Крафт и рецепты",
        {
            "recipe": ("Рецепты", "recipe"),
            "diy": ("Изготовление", "crafting|diy|workbench|blueprint"),
        },
    ),
    "build": (
        "Строительство",
        {
            "house": (
                "Дома и сооружения",
                "building(?!pipeline)|house(?!keep)|construction",
            ),
            "edit": (
                "Редактор мира",
                "worldedit|terrainbrush|rollerbrush|ugc\\.region",
            ),
        },
    ),
    "home": (
        "Мебель и декор",
        {
            "furniture": ("Мебель", "furniture"),
            "decor": ("Декор и ковры", "decoration|carpet|wallpaper|ornament"),
        },
    ),
    "look": (
        "Одежда и внешность",
        {
            "outfit": (
                "Гардероб",
                "costume|outfit|cloth(?!simulation)|dressup|wardrobe|hatshop",
            ),
            "avatar": (
                "Настройка внешности",
                "hairdye|hairstyle|makeup|avatarshape|faceedit",
            ),
        },
    ),
    "goals": (
        "Задания и достижения",
        {
            "quest": (
                "Задания",
                "(?<!re)quest(?!ion)|(?<![dsrme])mission(?!ing)|dailytask",
            ),
            "achievement": ("Достижения", "achievement|milestone"),
        },
    ),
    "games": (
        "Мини-игры",
        {
            "persona": ("Игры с NPC", "npcpersonagame|hangoutgame"),
            "rhythm": ("Танцы и ритм", "(?<!avoi)dance|rhythmshow"),
            "mini": ("Другие игры", "minigame|snowball|qte|quiz|gemstone"),
        },
    ),
    "museum": (
        "Коллекционирование",
        {
            "gallery": (
                "Галереи и каталоги",
                "gallery|codex|collectionmodule|collectionutil|collectible|museum",
            )
        },
    ),
    "trade": (
        "Экономика",
        {
            "shop": ("Магазины и торговля", "(?<!work)shop|purchase|trader|auction"),
            "money": ("Валюты", "(?<!con)currency|coin(?!cid)|wallet|cashier"),
        },
    ),
    "transport": (
        "Транспорт",
        {
            "road": (
                "Машины",
                "vehicle|car(?:controller|data|model|modification|move|speed|_)|driving",
            ),
            "boat": ("Лодки и корабли", "boat|sailing|spaceship"),
        },
    ),
    "world": (
        "Планеты и исследование",
        {
            "planet": ("Планеты и острова", "planet|island|galaxy|starsea"),
            "explore": (
                "Карта и исследование",
                "worldmap|explor(?:e|ation)|teleport|terrain|waypoint",
            ),
        },
    ),
    "climate": (
        "Погода и время",
        {
            "weather": ("Погода", "weather|rainfall|snowfall"),
            "season": ("Сезоны и время", "season|daytime|daynight|calendar|timeofday"),
        },
    ),
    "social": (
        "Мультиплеер и общение",
        {
            "friends": (
                "Друзья и визиты",
                "friend(?!ly)|multiplayer|coopgame|visitplayer|playerintimacy",
            ),
            "chat": ("Чат и почта", "chat(?!ter)|mailbox|letterid|(?<!r)emote"),
        },
    ),
    "events": (
        "События",
        {
            "activity": (
                "Активности и праздники",
                "activity|festival|birthday|celebration|firework",
            )
        },
    ),
    "story": (
        "Диалоги и локализация",
        {
            "dialog": ("Диалоги и сцены", "dialog|cutscene|subtitle"),
            "language": (
                "Языки и тексты",
                "textmap|localiz|localis|translation|language",
            ),
        },
    ),
    "gather": (
        "Ресурсы и инструменты",
        {
            "gathering": ("Добыча", "mining|chopping|shovel|axemine|pickup"),
            "items": ("Инвентарь", "inventory|backpack|itemconfig|itemdata|packetitem"),
        },
    ),
    "photo": (
        "Фотография",
        {"camera": ("Фоторежим", "photograph|photomode|takephoto")},
    ),
    "technical": (
        "Технический указатель",
        {
            "sdk": ("SDK и веб-интерфейс", "mihoyo\\.?sdk|webview"),
            "engine": (
                "Unity и библиотеки",
                "^unity|^cinemachine|^animancer|^spine|^messagepack",
            ),
            "audio": ("Звук и видео", "wwise|criware|audio|^ak\\."),
            "dev": (
                "Тестирование и отладка",
                "debug|gametest|\\.gm\\b|^gm\\.|profiler|simulation",
            ),
            "entities": ("Сущности и поведение", r"\.entities\b|\.ai\b|gameplayabilit"),
            "sharing": ("Переменные и Lua", r"\.datasharing|\.luabridge"),
            "network": ("Сеть и протокол", r"^proto$|\.network|rpcdriver"),
            "graphics": (
                "Графика и анимация",
                r"rendering|shader|animation|\.hygcamera|\.performance",
            ),
            "control": ("Ввод и интерфейс", r"\.input|\.ui\b|inputhandler"),
            "other": ("Без тематической метки", "(?!)"),
        },
    ),
}
RULES = [
    (parent, key, re.compile(pattern, re.IGNORECASE))
    for parent, (_, children) in TREE.items()
    for key, (_, pattern) in children.items()
]


def classify(name, cls="", namespace="", assembly=""):
    fields = dict(name=name, **{"class": cls}, namespace=namespace, assembly=assembly)
    game = (
        not assembly
        or assembly.startswith("Assembly-")
        or namespace.startswith("miHoYo.HYG")
    )
    result = []
    for group, key, pattern in RULES:
        if group != "technical" and not game:
            continue
        for field, value in fields.items():
            hit = pattern.search(value)
            if hit:
                result.append((key, field, hit.group()))
                break
    return result or [("other", "assembly", assembly)]


def persona_part(name, cls):
    if cls == "NPCPersonaGameModule" and name.startswith("NpcPersonaGameModule."):
        part = name.split(".", 1)[1]
        if part in PERSONA:
            return part
    return None


def primary(tags):
    return next(
        label
        for _, children in TREE.values()
        for key, (label, _) in children.items()
        if key == tags[0][0]
    )
