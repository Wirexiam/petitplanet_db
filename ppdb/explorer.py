"""Автономный каталог открытых ресурсов Unity. Запуск python -m ppdb.explorer."""

import argparse
import base64
import hashlib
import json
import os
import struct
import sys
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from ppdb.config import HOME, settings
from ppdb.mesh import geometry, obj_text
from ppdb.serialization import TextAsset
from ppdb.storage import readonly


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def identify(head, size):
    if head.startswith(b"UnityFS\0"):
        return "UnityFS"
    if len(head) < 20:
        return None
    meta, length, version, offset = struct.unpack_from(">4I", head)
    if version == 22 and len(head) >= 48:
        meta, length, offset = struct.unpack_from(">IQQ", head, 20)
    if 17 <= version <= 22 and length == size and 0 < meta < offset <= length and head[16] in (0, 1):
        return f"SerializedFile v{version}"
    return None


def candidates(root, paths):
    for path in paths:
        if not path.is_file() or not path.resolve().is_relative_to(root):
            continue
        with path.open("rb") as f:
            kind = identify(f.read(48), path.stat().st_size)
        if kind:
            yield path, kind


def references(value, field=""):
    if isinstance(value, dict):
        if "m_FileID" in value and "m_PathID" in value:
            if value["m_PathID"]:
                yield field, int(value["m_FileID"]), str(value["m_PathID"])
            return
        for k, v in value.items():
            yield from references(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from references(v, field)


def browser_values(value):
    """JSON в браузере не должен округлять ссылки int64."""
    if isinstance(value, dict):
        return {k: str(v) if k == "m_PathID" else browser_values(v) for k, v in value.items()}
    if isinstance(value, list):
        return [browser_values(v) for v in value]
    if type(value) is int and abs(value) >= 2**53:
        return str(value)
    return value


def store(dest, blob, suffix):
    key = sha(blob) + suffix
    path = dest / key
    if not path.exists() or sha(path.read_bytes()) != key[:64]:
        path.write_bytes(blob)
    return "resources/" + key


def picture(dest, img):
    from io import BytesIO

    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return dict(preview=store(dest, buffer.getvalue(), ".png"), width=img.width, height=img.height)


def attach(row, o, raw, dest, path, loose):
    kind = row["type"]
    if kind == "TextAsset":
        asset = TextAsset.parse(raw)
        row["name"] = asset.name
        row["payload"] = store(dest, asset.payload, ".bytes")
        try:
            from ppdb.serialization import text

            value = text(asset.payload)
            if "\0" not in value:
                row["text"] = value[:32000]
                row["truncated"] = len(value) > 32000
        except UnicodeError:
            pass
    elif kind == "Mesh":
        if o.assets_file.unity_version != "2022.3.43f1":
            raise ValueError("unverified mesh version")
        mesh = geometry(raw)
        row.update(mesh=mesh, name=mesh["name"], obj=store(dest, obj_text(mesh).encode(), ".obj"))
    elif kind in ("Texture2D", "Sprite"):
        if loose and kind == "Texture2D" and o.assets_file.unity_version == "2022.3.43f1":
            from ppdb.unity_index_v22 import texture

            name, _, _, _, img, *_ = texture(o, path)
            row["name"] = name
        else:
            image_object = o.read()
            img = (
                None
                if kind == "Texture2D" and not (image_object.m_Width and image_object.m_Height)
                else image_object.image
            )
        if img:
            row.update(picture(dest, img))
        else:
            row["note"] = "Нет пиксельных данных"


def index_file(path, root, kind, dest, known=None, expected=None):
    import UnityPy
    from fsspec.implementations.memory import MemoryFileSystem

    file = path.relative_to(root).as_posix()
    raw = path.read_bytes()
    fingerprint = sha(raw)
    if expected and expected != fingerprint:
        raise ValueError("file changed since database build")
    env = UnityPy.Environment(fs=MemoryFileSystem())
    companion = path.with_name(path.name + ".resS")
    if companion.is_file():
        if not companion.resolve().is_relative_to(root):
            raise ValueError("stream outside input")
        env.load_file(companion.read_bytes(), name=companion.name)
    env.load_file(raw, name=path.name)
    items = []
    pending = []
    for o in env.objects:
        asset = o.assets_file
        sub = asset.name if kind == "UnityFS" else ""
        src = file + ("!" + sub if sub else "")
        pid = str(o.path_id)
        blob = o.get_raw_data()
        label = (known or {}).get((file, pid))
        item = dict(
            source=src,
            file=file,
            id=pid,
            type=o.type.name,
            offset=o.byte_start,
            bytes=o.byte_size,
            sha256=sha(blob),
            classID=o.type.value,
            unity=asset.unity_version,
        )
        if label:
            item.update(label)
        if not item.get("name"):
            try:
                item["name"] = o.peek_name() or ""
            except Exception:
                item["name"] = ""
        if o.type.name in {
            "MonoScript",
            "GameObject",
            "Transform",
            "RectTransform",
            "MonoBehaviour",
            "Sprite",
            "Material",
        }:
            try:
                partial = o.type.name == "MonoBehaviour" and not getattr(o.serialized_type, "node", None)
                tree = o.read_typetree(check_read=not partial)
                if partial:
                    item["partial"] = True
                else:
                    if o.type.name in ("MonoScript", "GameObject", "Transform", "RectTransform"):
                        item["properties"] = browser_values(tree)
                    elif o.type.name == "MonoBehaviour":
                        item["properties"] = browser_values(
                            {
                                k: v
                                for k, v in tree.items()
                                if k
                                in (
                                    "m_Text",
                                    "m_Name",
                                    "m_Enabled",
                                    "m_GameObject",
                                    "m_Script",
                                    "m_Sprite",
                                    "m_Color",
                                )
                            }
                        )
                for field, fid, ref in references(tree):
                    target = src if not fid else None
                    if 0 < fid <= len(asset.externals):
                        target = asset.externals[fid - 1].path.replace("\\", "/").rsplit("/", 1)[-1]
                    if target:
                        pending.append(((src, pid), field, (target, ref), bool(fid)))
            except Exception as exc:
                item["fieldsError"] = type(exc).__name__
        try:
            attach(item, o, blob, dest, path, kind != "UnityFS")
        except Exception as exc:
            item["note"] = "Предпросмотр недоступен · " + type(exc).__name__
        items.append(item)
    return (
        dict(path=file, format=kind, sha256=fingerprint, bytes=len(raw), objects=len(items)),
        items,
        pending,
    )


def dataset(root, paths, dest, db=None):
    dest.mkdir(parents=True, exist_ok=True)
    records = []
    files = []
    links = []
    known = None
    hashes = {}
    revision = None
    if db:
        revision = db.execute("SELECT value FROM build WHERE key='revision'").fetchone()[0]
        hashes = dict(db.execute("SELECT path,sha256 FROM files"))
        sources = dict(db.execute("SELECT source,path FROM assets"))
        known = {
            (sources[src], str(pid)): dict(name=name)
            for name, src, pid in db.execute("SELECT name,source,path_id FROM objects")
        }
        for text, component, scope, src, pid in db.execute(
            "SELECT text,component,scope,source,path_id FROM ui_labels"
        ):
            known[sources[src], str(pid)].update(label=text, component=component, scope=scope)
        for key, src, pid in db.execute("SELECT resource,source,path_id FROM resource_paths"):
            known[sources[src], str(pid)].setdefault("resources", []).append(key)
        for a, p, k, b, q in db.execute("SELECT * FROM edges"):
            links.append(((sources[a], str(p)), k, (sources[b], str(q)), False))
        for a, p, b, q in db.execute("SELECT * FROM resource_refs"):
            links.append(((sources[a], str(p)), "dependency", (sources[b], str(q)), False))
    for file, kind in candidates(root, paths):
        key = file.relative_to(root).as_posix()
        companion = file.with_name(file.name + ".resS")
        if (
            db
            and companion.is_file()
            and (
                not companion.resolve().is_relative_to(root)
                or sha(companion.read_bytes()) != hashes.get(companion.relative_to(root).as_posix())
            )
        ):
            raise ValueError("stream changed since database build")
        try:
            info, items, pending = index_file(file, root, kind, dest, known, hashes.get(key))
        except Exception as exc:
            if db:
                raise
            files.append(dict(path=key, format=kind, objects=0, error=type(exc).__name__))
            continue
        print(key, len(items), flush=True)
        files.append(info)
        records.extend(items)
        links.extend(pending)
    index = {(r["source"], r["id"]): i for i, r in enumerate(records)}
    if not index or len(index) != len(records) or (db and known.keys() - index.keys()):
        raise ValueError("empty, ambiguous or incomplete object index")
    aliases = defaultdict(set)
    for src, _ in index:
        aliases[src.rsplit("!", 1)[-1].rsplit("/", 1)[-1].lower()].add(src)
    edges = set()
    for owner, field, target, external in links:
        if external:
            names = aliases[target[0].lower()]
            if len(names) == 1:
                target = (next(iter(names)), target[1])
            else:
                target = ("", target[1])
        if target in index:
            canonical = {
                "m_GameObject": "owner",
                "m_Script": "script",
                "m_Father": "parent",
                "m_Sprite": "sprite",
            }
            edges.add((index[owner], canonical.get(field, field), index[target]))
        else:
            records[index[owner]].setdefault("unresolved", []).append([field, *target])
    duplicates = Counter(r["sha256"] for r in records)
    for r in records:
        r["copies"] = duplicates[r["sha256"]]
    return dict(revision=revision, files=files, items=records, edges=sorted(edges))


def publish(out, catalog):
    # Chrome блокирует download между локальными file: URL. Сохраняем одну копию на хеш.
    catalog["downloads"] = {
        key: base64.b64encode((out / key).read_bytes()).decode("ascii")
        for key in sorted(
            {item[k] for item in catalog["items"] for k in ("preview", "obj", "payload") if k in item}
        )
    }
    temp = out / "catalog.tmp"
    with temp.open("w", encoding="utf8") as f:
        f.write("const catalog=")
        json.dump(catalog, f, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
        f.write(";\n")
    os.replace(temp, out / "catalog.js")
    template = (HOME / "explorer.html").read_text("utf8")
    page = (
        template.replace('href="index.html"', 'href="../../index.html"')
        .replace('href="explorer.css"', 'href="../../explorer.css"')
        .replace('src="explorer.js"', 'src="../../explorer.js"')
        .replace("generated/explorer/catalog.js", "catalog.js")
    )
    (out / "index.html").write_text(page, "utf8")
    print(
        len(catalog["items"]),
        len(catalog["edges"]),
        {
            k: sum(k in row for row in catalog["items"])
            for k in ("mesh", "preview", "payload", "note", "fieldsError")
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=HOME / "config.local.json")
    parser.add_argument("--input", type=Path, help="Локальный открытый файл или каталог Unity")
    args = parser.parse_args()
    # Выбор Python-реализации до первого импорта UnityPy в автономном процессе.
    sys.modules["UnityPy.UnityPyBoost"] = None
    out = HOME / "generated" / ("custom" if args.input else "explorer")
    if args.input:
        seed = args.input.resolve(strict=True)
        if seed in out.resolve().parents or seed.is_relative_to(out.resolve()):
            raise ValueError("input and output overlap")
        data = dataset(
            seed.parent if seed.is_file() else seed,
            [seed] if seed.is_file() else sorted(seed.rglob("*")),
            out / "resources",
        )
    else:
        root = settings(args.config)["client"]
        with closing(readonly(HOME / "PetitPlanet.sqlite")) as db:
            paths = [
                root / name
                for (name,) in db.execute(
                    "SELECT path FROM localization_audit WHERE category IN ('Unity','UnityFS') ORDER BY path"
                )
            ]
            data = dataset(root, paths, out / "resources", db)
            report = HOME / "generated/control/integrity.json"
            if report.exists():
                result = json.loads(report.read_bytes())
                if result["revision"] == data["revision"]:
                    data["integrity"] = result
    publish(out, data)


if __name__ == "__main__":
    main()
