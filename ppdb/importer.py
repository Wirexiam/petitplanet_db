import csv
import hashlib
import json
import wave
from pathlib import Path

from PIL import Image

from ppdb import reader, scraper, sophon_audit
from ppdb.domain import classify, persona_part, primary
from ppdb.normalize import text_asset
from ppdb.serialization import TextAsset
from ppdb.unity_index_v22 import open_file, target, texture


def preview(db, dest, image, name, kind, source, pid):
    w, h = image.size
    image = image.convert("RGBA")
    image.thumbnail((512, 512), Image.Resampling.LANCZOS)
    digest = hashlib.sha256(f"{image.size}".encode() + image.tobytes()).hexdigest()
    filename = dest / (digest + ".png")
    if not filename.exists():
        image.save(filename)
    db.execute(
        "INSERT INTO images VALUES (?,?,?,?,?,?,?)",
        (name, kind, "generated/images/" + filename.name, w, h, source, pid),
    )


def inventory(db, cfg, dest, revision):
    root = cfg["client"]
    sophon = sophon_audit.load(cfg, revision)
    paths = {p.relative_to(root).as_posix(): p for p in sorted(root.rglob("*")) if p.is_file()}
    if sophon.keys() - paths.keys():
        raise ValueError("Sophon files missing")
    for path, p in paths.items():
        size = p.stat().st_size
        expected, md5, chunks = sophon.get(path, (size, "", []))
        sha = hashlib.sha256()
        check = hashlib.md5(usedforsecurity=False)
        with p.open("rb") as f:
            for block in iter(lambda: f.read(4194304), b""):
                sha.update(block)
                if md5:
                    check.update(block)
            if size != expected or (md5 and check.hexdigest() != md5):
                raise ValueError(f"Sophon: {path}")
            f.seek(0)
            ext = p.suffix.lower()
            parsed = ext in (".pck", ".usm")
            db.execute(
                "INSERT INTO files VALUES (?,?,?,?,?,?,?,?)",
                (
                    p.name,
                    ext,
                    path,
                    size,
                    len(chunks),
                    md5,
                    "parsed" if parsed else "inventory",
                    sha.hexdigest(),
                ),
            )
            db.executemany("INSERT INTO chunks VALUES (?,?,?,?,?)", chunks)
            if parsed:
                rows = list((reader.video if ext == ".usm" else reader.banks)(f, size))
                db.executemany(
                    "INSERT INTO media VALUES (?,?,?,?,?,?)",
                    [(k, i, lang, path, o, b) for k, i, lang, o, b in rows],
                )
                if ext == ".pck":
                    headers = []
                    for kind, ident, lang, offset, length in sorted(rows, key=lambda r: r[3]):
                        header = reader.audio_header(f, offset, length)
                        if header:
                            headers.append((kind, ident, lang, path, offset, *header))
                    db.executemany("INSERT INTO audio_headers VALUES (?,?,?,?,?,?,?,?,?,?,?)", headers)
                if ext == ".usm":
                    tags = classify(p.name)
                    db.execute(
                        "INSERT INTO videos VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            p.name,
                            primary(tags),
                            path,
                            size,
                            int("Tutorial" in p.parts),
                            *reader.video_info(f, rows),
                        ),
                    )
                    db.executemany(
                        "INSERT INTO video_tags VALUES (?,?,?,?)",
                        [(path, key, hit, "mention" if hit else "fact") for key, _, hit in tags],
                    )
            elif ext == ".wav":
                with wave.open(f) as a:
                    db.execute(
                        "INSERT INTO audio VALUES (?,?,?,?,?)",
                        (path, a.getnchannels(), a.getframerate(), 8 * a.getsampwidth(), a.getnframes()),
                    )
            elif ext == ".png":
                with Image.open(f) as image:
                    preview(db, dest, image, p.name, "PNG", path, 0)


def manifests(db, data, revision):
    sa = data / "StreamingAssets"
    catalog = json.loads((sa / "res_package_catalog.json").read_bytes())
    if catalog["resRevision"] != revision:
        raise ValueError("catalog revision")
    db.executemany(
        "INSERT INTO packages VALUES (?,?,?,?)",
        [
            (s, p["packageId"], p["packageType"], int(p["alwaysInstalled"]))
            for p in catalog["packages"]
            for s in p["content"]
        ],
    )
    with (sa / "res_versions.json").open(encoding="utf-8-sig", newline="") as f:
        db.executemany(
            "INSERT INTO versions VALUES (?,?,?,?)",
            [(r["FilePath"], r["packageId"], int(r["FileSize"]), r["md5"]) for r in csv.DictReader(f)],
        )
    file = "ScriptingAssemblies.json"
    db.executemany(
        "INSERT INTO assemblies VALUES (?,?)",
        [(s, file) for s in json.loads((data / file).read_bytes())["names"]],
    )
    file = "RuntimeInitializeOnLoads.json"
    db.executemany(
        "INSERT INTO startup VALUES (?,?,?,?,?,?)",
        [
            (r["methodName"], r["className"], r["nameSpace"], r["assemblyName"], r["loadTypes"], file)
            for r in json.loads((data / file).read_bytes())["root"]
        ],
    )
    for name in [
        "StreamingAssets/pacMate.json",
        "StreamingAssets/res_revision.json",
        "Plugins/x86_64/vk_swiftshader_icd.json",
    ]:
        if (data / name).is_file():
            db.executemany(
                "INSERT INTO configs VALUES (?,?,?)",
                [
                    (name, k, json.dumps(v, ensure_ascii=False))
                    for k, v in json.loads((data / name).read_bytes()).items()
                ],
            )


def unity(db, cfg, dest):
    data = cfg["client"] / "PetitPlanet_Data"
    names = {Path(n).name.lower(): n for n in cfg["unity"]}
    edges = set()
    ids = set()
    versions = set()
    for src in cfg["unity"]:
        path = data / src
        asset = open_file(path)
        versions.add(asset.unity_version)
        db.execute("INSERT INTO assets VALUES (?,?)", (src, "PetitPlanet_Data/" + src))
        db.executemany(
            "INSERT INTO dependencies VALUES (?,?,?)",
            [(src, i, e.path) for i, e in enumerate(asset.externals, 1)],
        )
        for pid, o in asset.objects.items():
            t = o.type.value
            raw = o.get_raw_data()
            obj = o.read(check_read=t != 114) if t in (1, 4, 114, 115, 213, 224) else None
            name = getattr(obj, "m_Name", "")
            if t == 49:
                serialized = TextAsset.parse(raw)
                if serialized.serialize() != raw:
                    raise ValueError("TextAsset roundtrip mismatch")
                name = serialized.name
            if t in (21, 43, 74, 91, 128):
                length = int.from_bytes(raw[:4], "little")
                if length > len(raw) - 4:
                    raise ValueError("name bounds")
                name = raw[4 : 4 + length].decode("utf8")
            if t == 28:
                name, w, h, fmt, image, stream, offset, length = texture(o, path)
            label = name or f"{o.type.name} #{pid}"
            db.execute(
                "INSERT INTO objects VALUES (?,?,?,?,?,?,?,?)",
                (
                    label,
                    o.type.name,
                    src,
                    pid,
                    t,
                    o.byte_start,
                    o.byte_size,
                    hashlib.sha256(raw).hexdigest(),
                ),
            )
            ids.add((src, pid))

            def link(kind, ptr, src=src, pid=pid, asset=asset):
                if ptr.m_PathID:
                    edges.add((src, pid, kind, *target(asset, src, ptr, names)))

            if t == 115:
                cls, ns, asm = obj.m_ClassName, obj.m_Namespace, obj.m_AssemblyName
                tags = classify(name, cls, ns, asm)
                db.execute(
                    "INSERT INTO script_info VALUES (?,?,?,?,?,?)", (src, pid, primary(tags), cls, ns, asm)
                )
                db.executemany(
                    "INSERT INTO tags VALUES (?,?,?,?,?,?)",
                    [(src, pid, k, f, v, "fact" if k == "other" else "mention") for k, f, v in tags],
                )
                part = persona_part(name, cls)
                if part:
                    db.execute("INSERT INTO persona VALUES (?,?,?,?)", (part, src, pid, "fact"))
                    db.execute(
                        "INSERT INTO notes VALUES (?,?,?,?,?)",
                        (part, "Проверить доступность и условия запуска в игре.", "verify", src, pid),
                    )
                    if part == "InsectFight":
                        db.execute(
                            "INSERT INTO notes VALUES (?,?,?,?,?)",
                            (
                                "Связь с ConfigVarIsInsectFightWin",
                                "Возможна связь по общему фрагменту InsectFight. Прямой вызов не установлен.",
                                "hypothesis",
                                src,
                                pid,
                            ),
                        )
            elif t == 1:
                for pair in obj.m_Component:
                    link("component", pair.component)
            elif t == 114:
                link("script", obj.m_Script)
                link("owner", obj.m_GameObject)
            elif t in (4, 224):
                link("parent", obj.m_Father)
                link("owner", obj.m_GameObject)
            elif t == 49:
                text_asset(db, name, serialized.payload, src, pid)
            elif o.type.name == "ResourceManager":
                scraper.manager(db, asset, src, pid, o.read(), names)
            elif t == 28:
                db.execute(
                    "INSERT INTO textures VALUES (?,?,?,?,?,?,?,?,?)",
                    (name, w, h, fmt, src, pid, stream, offset, length),
                )
                if image:
                    preview(db, dest, image, name, "Texture2D", src, pid)
            elif t == 213:
                rect = obj.m_Rect
                link("texture", obj.m_RD.texture)
                db.execute(
                    "INSERT INTO sprites VALUES (?,?,?,?,?,?,?)",
                    (name, rect.x, rect.y, rect.width, rect.height, src, pid),
                )
                scraper.sprite_word(db, name, obj.m_RD.settingsRaw, src, pid)
                preview(db, dest, obj.image, name, "Sprite", src, pid)
    for row in sorted(edges):
        table = "edges" if row[3:] in ids else "unresolved"
        db.execute(f"INSERT INTO {table} VALUES (?,?,?,?,?)", row)
    if len(versions) != 1:
        raise ValueError("Unity version mismatch")
    return versions.pop()


def populate(db, cfg, dest):
    root = cfg["client"]
    data = root / "PetitPlanet_Data"
    info = json.loads((data / "StreamingAssets/res_revision.json").read_bytes())
    rev = info["revision"]
    version = next(
        line.split("=", 1)[1]
        for line in (root / "config.ini").read_text("utf-8-sig").splitlines()
        if line.startswith("game_version=")
    )
    print("Unity", version, rev, flush=True)
    db.execute("PRAGMA defer_foreign_keys=ON")
    engine = unity(db, cfg, dest)
    manifests(db, data, rev)
    print("Инвентаризация и проверка манифеста", flush=True)
    inventory(db, cfg, dest, rev)
    db.executemany(
        "INSERT INTO build VALUES (?,?,?)",
        [
            ("revision", rev, "StreamingAssets/res_revision.json"),
            ("version", version, "config.ini"),
            ("unity", engine, cfg["unity"][0]),
            (
                "sophon",
                cfg["sophon_manifest"].name
                if cfg.get("sophon_manifest")
                else ("CSV" if cfg.get("sophon_csv") else "—"),
                "Sophon",
            ),
            ("media", "AKPK/CRID", "StreamingAssets, Persistent"),
        ]
        + [
            (*line.split("=", 1), "boot.config")
            for line in (data / "boot.config").read_text().splitlines()
            if "=" in line
        ],
    )
    return rev, version, engine, info["platform"]
