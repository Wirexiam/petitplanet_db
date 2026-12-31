"""Независимые слои локализации. Только явные источники из текущего снимка."""

import hashlib
import json
import re
from pathlib import Path

from ppdb.serialization import TextAsset
from ppdb.text_formats import records


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def required(value):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError("nonempty string required")
    return value


def language(value):
    if not re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})*", required(value)):
        raise ValueError("locale")
    return value


def field(row, key, optional=False):
    v = row.get(key)
    if optional and v in (None, ""):
        return None
    if type(v) is int:
        return str(v)
    return required(v)


def resource(db, client, spec, revision):
    src = required(spec["source"])
    if "#" in src:
        asset, ident = src.rsplit("#", 1)
        pid = int(ident)
        match = db.execute(
            """SELECT a.path,o.offset,o.bytes,o.sha256 FROM texts t
         JOIN assets a USING(source) JOIN objects o USING(source,path_id)
         WHERE t.source=? AND t.path_id=?""",
            (asset, pid),
        ).fetchone()
        if db.execute(
            """SELECT 1 FROM translations WHERE source=? AND path_id=?
         UNION ALL SELECT 1 FROM resource_paths WHERE source=? AND path_id=?
         AND lower(substr(resource,1,instr(resource||'/','/')-1)) IN
         ('language','region','browser','config','js','perf','tdr')""",
            (asset, pid, asset, pid),
        ).fetchone():
            raise ValueError("service TextAsset")
    else:
        match = db.execute("SELECT path,0,bytes,sha256 FROM files WHERE path=?", (src,)).fetchone()
        if not src.startswith(("PetitPlanet_Data/StreamingAssets/", "PetitPlanet_Data/Persistent/")) or (
            Path(src).suffix.lower()
            not in (".json", ".csv", ".tsv", ".txt", ".bytes", ".bin", ".pb", ".protobuf", ".pak")
            or Path(src).name.lower()
            in ("res_versions.json", "res_package_catalog.json", "pacmate.json", "res_revision.json")
            or "sdk" in src.lower()
        ):
            raise ValueError("unsupported localization path")
    if not match:
        raise ValueError("missing localization source")
    path, offset, size, sha = match
    file = (client / path).resolve(strict=True)
    if not file.is_relative_to(client.resolve()) or size > 128 * 1024**2:
        raise ValueError("resource bounds")
    with file.open("rb") as f:
        f.seek(offset)
        raw = f.read(size)
    if digest(raw) != sha:
        raise ValueError("resource digest")
    db.execute(
        "INSERT OR IGNORE INTO localization_sources VALUES (?,?,?,?,?)",
        (src, path, sha, spec["format"], revision),
    )
    if (
        db.execute("SELECT layout FROM localization_sources WHERE source=?", (src,)).fetchone()[0]
        != spec["format"]
    ):
        raise ValueError("conflicting layouts")
    return TextAsset.parse(raw).payload if "#" in src else raw


def official(db, cfg, revision):
    # Совместимость с проверенными таблицами из схемы 4.
    for text, speaker, line, locale, pos, src, pid in db.execute(
        "SELECT text,speaker,line_id,locale,position,source,path_id FROM dialogue_lines"
    ):
        uid = f"{src}#{pid}"
        db.execute(
            """INSERT OR IGNORE INTO localization_sources
          SELECT ?,a.path,o.sha256,?,? FROM assets a JOIN objects o USING(source)
          WHERE a.source=? AND o.path_id=?""",
            (uid, cfg["dialogue_sources"][uid], revision, src, pid),
        )
        locale = language(locale or cfg.get("dialogue_locales", {}).get(uid, "und"))
        db.execute(
            "INSERT INTO official_strings VALUES (?,?,?,?,?,?,'fact')",
            (text, locale, uid, line, uid, str(pos)),
        )
        db.execute(
            "INSERT INTO localization_links VALUES (?,?,?,?,?,?,?,?)",
            (line, uid, locale, speaker, None, line, uid, str(pos)),
        )
    for spec in cfg.get("localization_tables", []):
        src = spec["source"]
        group = required(spec["collection"])
        role = spec["role"]
        if role not in ("strings", "links"):
            raise ValueError("table role")
        raw = resource(db, cfg["client"], spec, revision)
        prefix = spec.get("keys", [])
        mapped = spec.get("columns", {})
        count = 0
        for address, original in records(raw, spec):
            row = {k: original[v] for k, v in mapped.items()} if mapped else original
            key = field(row, "id")
            locale = language(row.get("locale") or spec.get("locale"))
            if spec.get("locale") and spec["locale"] != locale:
                raise ValueError("locale mismatch")
            locator = json.dumps([prefix, address], ensure_ascii=False)
            if role == "strings":
                db.execute(
                    "INSERT INTO official_strings VALUES (?,?,?,?,?,?,'fact')",
                    (required(row["text"]), locale, group, key, src, locator),
                )
            ids = [field(row, k, True) for k in ("speaker", "quest", "line")]
            if role == "links" or any(ids):
                db.execute(
                    "INSERT INTO localization_links VALUES (?,?,?,?,?,?,?,?)",
                    (key, group, locale, *ids, src, locator),
                )
            count += 1
        if not count:
            raise ValueError("empty localization input")


def derived(db, cfg, revision):
    for layer in ("mt", "ocr"):
        path = cfg.get(layer + "_input")
        if not path:
            continue
        source = layer + "/" + path.name + "#" + digest(path.read_bytes())
        with path.open(encoding="utf-8-sig") as file:
            for number, line in enumerate(file, 1):
                r = json.loads(line)
                if r["revision"] != revision:
                    raise ValueError("wrong revision")
                start = (required(r["text"]), language(r["locale"]), required(r["engine"]))
                end = (source, number, revision)
                if layer == "mt":
                    hit = db.execute(
                        """SELECT path,offset,text FROM transcriptions
                     WHERE id=? AND sha256=? AND model=? AND model_sha=?""",
                        (r["id"], r["clip_sha"], r["model"], r["model_sha"]),
                    ).fetchone()
                    if not hit or digest(hit[2].encode("utf8")) != r["input_sha"]:
                        raise ValueError("translation origin")
                    db.execute(
                        "INSERT INTO machine_translations VALUES (?,?,?,?,?,?,?,?,?,?,'verify')",
                        (*start, *hit[:2], r["model"], r["input_sha"], *end),
                    )
                else:
                    name = Path(required(r["frame"]))
                    frame = (path.parent / name).resolve(strict=True)
                    if (
                        name.is_absolute()
                        or not frame.is_relative_to(path.parent.resolve())
                        or frame.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp")
                    ):
                        raise ValueError("frame path")
                    if type(r["time_ms"]) is not int or digest(frame.read_bytes()) != r["image_sha"]:
                        raise ValueError("frame origin")
                    from PIL import Image

                    with Image.open(frame) as img:
                        img.verify()
                    db.execute(
                        "INSERT INTO subtitle_ocr VALUES (?,?,?,?,?,?,?,?,?,?,'verify')",
                        (*start, r["image_sha"], name.as_posix(), r["time_ms"], r.get("confidence"), *end),
                    )
