"""Плоские наборы для автономного интерфейса и обмена."""

import csv
import json
from pathlib import Path

from ppdb.storage import readonly

SECTIONS = {
    "scripts": "Скрипты",
    "videos": "Видеоролики",
    "images": "Изображения",
    "persona": "Игры с NPC",
    "persona_mentions": "Упоминания игр NPC",
    "audio_headers": "Заголовки Wwise",
    "text_layers": "Происхождение текстов",
    "official_strings": "Официальная локализация",
    "localized_lines": "Тексты · персонажи и задания",
    "localization_sources": "Источники локализации",
    "transcriptions": "Транскрипции по моделям",
    "machine_translations": "Переводы расшифровок",
    "subtitle_ocr": "Субтитры · OCR",
    "package_languages": "Языки пакетов Wwise",
    "localization_scripts": "TextMap и связанные классы",
    "localization_audit": "Аудит локализации",
    "coverage": "Покрытие игрового контента",
    "dialogue_lines": "Реплики из таблиц",
    "speech_lines": "Совпадения распознавания",
    "voice_readings": "Английские записи · ASR",
    "content_evidence": "Сюжет и персонажи · аудио",
    "item_claims": "Свойства предметов из реплик",
    "structures": "Массивы и таблицы",
    "resource_paths": "Пути ресурсов Unity",
    "resource_refs": "Зависимости ресурсов",
    "sprite_flags": "Поля спрайтов",
    "ui_labels": "Интерфейс · отдельно от сюжета",
    "notes": "Вопросы исследования",
    "objects": "Объекты Unity",
    "edges": "Связи объектов",
    "unresolved": "Неразрешённые ссылки",
    "bindings": "Привязки скриптов",
    "textures": "Текстуры",
    "sprites": "Спрайты",
    "texts": "Текстовые ресурсы",
    "configs": "Конфигурации",
    "lua": "Функции Lua",
    "dictionary": "Сопоставление SDK",
    "translations": "Словари SDK",
    "audio": "Заголовки WAV",
    "assemblies": "Сборки",
    "startup": "Инициализация",
    "dependencies": "Зависимости Unity",
    "files": "Файлы",
    "chunks": "Блоки Sophon",
    "media": "Медиазаписи",
    "versions": "Манифест ресурсов",
    "packages": "Пакеты",
    "build": "Параметры сборки",
    "releases": "Версии клиента",
    "changes": "Изменения",
    "categories": "Категории",
    "tags": "Метки скриптов",
    "video_tags": "Метки роликов",
    "statuses": "Достоверность",
}
SOURCES = {
    "translations": "TextAsset",
    "dictionary": "translations/sdk_ui",
    "versions": "StreamingAssets/res_versions.json",
    "packages": "StreamingAssets/res_package_catalog.json",
    "releases": "config.ini + res_revision.json",
    "changes": "fingerprints",
    "categories": "ppdb/domain.py",
    "statuses": "ppdb/domain.py",
    "coverage": "ppdb/content.py",
}


def rows(db, key):
    if key not in SECTIONS:
        raise KeyError(key)
    cursor = db.execute("SELECT * FROM " + key)
    return [c[0] for c in cursor.description], cursor


def index_and_write(db, path):
    with path.open("w", encoding="utf8") as js:
        js.write("const DATA={};\n")
        for key, label in SECTIONS.items():
            cols, cursor = rows(db, key)
            values = cursor.fetchall()
            print(key, len(values), flush=True)

            def evidence(cols=cols, key=key, values=values):
                for i, row in enumerate(values):
                    r = dict(zip(cols, row, strict=True))
                    source = r.get("source") or SOURCES.get(key) or r.get("path") or key
                    if "path_id" in r:
                        source += f"#{r['path_id']}"
                    status = r.get("status", "fact")
                    yield key, i, source, status, " ".join(str(x) for x in row if x is not None)

            db.executemany("INSERT INTO search VALUES (?,?,?,?,?)", evidence())
            js.write(
                "DATA."
                + key
                + "="
                + json.dumps([label, cols, values], ensure_ascii=False, separators=(",", ":"))
                + ";\n"
            )


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export(database, directory, keys):
    directory = Path(directory)
    directory.mkdir(exist_ok=True, parents=True)
    db = readonly(database)
    try:
        for key in keys:
            cols, cursor = rows(db, key)
            with (
                (directory / (key + ".json")).open("w", encoding="utf8") as j,
                (directory / (key + ".csv")).open("w", encoding="utf-8-sig", newline="") as c,
            ):
                writer = csv.writer(c, delimiter=";")
                writer.writerow(cols)
                j.write("[")
                for i, row in enumerate(cursor):
                    if i:
                        j.write(",\n")
                    json.dump(dict(zip(cols, row, strict=True)), j, ensure_ascii=False)
                    writer.writerow([safe_cell(v) for v in row])
                j.write("]\n")
    finally:
        db.close()
