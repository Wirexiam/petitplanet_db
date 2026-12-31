"""Нормализация TextAsset. Содержимое никогда не исполняется."""

import csv
import json
import re

from ppdb.serialization import text


def text_asset(db, name, raw, src, pid):
    try:
        body = text(raw)
    except UnicodeDecodeError:
        db.execute("INSERT INTO texts VALUES (?,?,?,?,?,?)", (name, "binary", src, pid, len(raw), None))
        return
    doc = None
    try:
        doc = json.loads(body)
        fmt = "JSON"
    except ValueError:
        fmt = "text"
        if name.endswith(".lua"):
            fmt = "Lua"
        elif body.lstrip().lower().startswith(("<!doctype html", "<html")):
            fmt = "HTML"
        elif name in ("AnnouncementDecideBySDK", "GetWebFPS", "WebViewJoyPadApi"):
            fmt = "JavaScript"
        elif name == "Cursors" and all(len(row) == 4 for row in csv.reader(body.splitlines())):
            fmt = "CSV"
    db.execute("INSERT INTO texts VALUES (?,?,?,?,?,?)", (name, fmt, src, pid, len(raw), body))
    if fmt == "Lua":
        for i, line in enumerate(body.splitlines(), 1):
            if re.search(r"\bfunction\b", line) and not line.lstrip().startswith("--"):
                db.execute("INSERT INTO lua VALUES (?,?,?,?,?)", (line.strip(), name, i, src, pid))
    if not isinstance(doc, dict):
        return
    if re.fullmatch("[a-z]{2}(-[a-z]{2})?", name):
        # Идентификация по форме словаря. Незнакомые наборы оставляем только в texts.
        if {"accept", "cancel"} <= doc.keys():
            scope = "sdk_ui"
        elif {"AD", "AE", "RU", "US"} <= doc.keys():
            scope = "sdk_country"
        else:
            return
        db.executemany(
            "INSERT INTO translations VALUES (?,?,?,?,?,?)",
            [(k, name, str(v), src, pid, scope) for k, v in doc.items()],
        )
    else:
        db.executemany(
            "INSERT INTO configs VALUES (?,?,?)",
            [(f"{src}#{pid}", k, json.dumps(v, ensure_ascii=False)) for k, v in doc.items()],
        )
