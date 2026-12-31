"""Стандартные ресурсы Unity и проверенная раскладка UI в 2022.3.43f1."""

import struct

from ppdb.serialization import (
    aligned_bytes,
    arrays,
    dialogue_rows,
    pack_bits,
    parse_table,
    serialize_table,
    unpack_bits,
)
from ppdb.unity_index_v22 import target


def manager(db, asset, src, pid, obj, names):
    def address(ptr):
        return target(asset, src, ptr, names)

    db.executemany(
        "INSERT INTO resource_paths VALUES (?,?,?,?,?,?)",
        [
            (name, *address(ptr), src, pid, i)
            for i, (name, ptr) in enumerate(obj.m_Container)
            if ptr.m_PathID
        ],
    )
    db.executemany(
        "INSERT INTO resource_refs VALUES (?,?,?,?)",
        [
            (*address(dep.m_Object), *address(ptr))
            for dep in obj.m_DependentAssets
            if dep.m_Object.m_PathID
            for ptr in dep.m_Dependencies
            if ptr.m_PathID
        ],
    )


def sprite_word(db, name, word, src, pid):
    widths = (1, 1, 4, 1, 25)
    fields = unpack_bits(word, widths)
    if pack_bits(fields, widths) != word:
        raise ValueError("sprite settings")
    db.execute("INSERT INTO sprite_flags VALUES (?,?,?,?,?,?,?,?,?)", (name, word, *fields, src, pid))


def ui_fields(db, data, engine):
    if engine != "2022.3.43f1":
        return
    rows = db.execute("""SELECT b.name,o.source,o.path_id,o.offset,o.bytes,s.namespace FROM bindings b
      JOIN objects o USING(source,path_id)
      JOIN script_info s ON s.source=b.script_source AND s.path_id=b.script_id
      WHERE (b.name IN ('Image','Text') AND s.namespace='UnityEngine.UI')
      OR (b.name IN ('HoYoImage','HoYoText') AND s.namespace='MiHoYo.SDK.HoYoUI')
      OR (b.name='TextMeshProUGUI' AND s.namespace='TMPro')""")
    for kind, src, pid, offset, size, ns in rows:
        with (data / src).open("rb") as file:
            file.seek(offset)
            blob = file.read(size)
        # m_Name и m_OnCullStateChanged с непустыми полями меняют раскладку.
        if len(blob) < 92 or blob[28:32] != bytes(4) or blob[84:88] != bytes(4):
            continue
        if kind.endswith("Image"):
            if len(blob) < 100:
                continue
            fid, ref = struct.unpack_from("<iq", blob, 88)
            if (
                not fid
                and ref
                and db.execute("SELECT 1 FROM sprites WHERE source=? AND path_id=?", (src, ref)).fetchone()
            ):
                db.execute("INSERT INTO edges VALUES (?,?,'sprite',?,?)", (src, pid, src, ref))
        else:
            pos = 88 if ns == "TMPro" else 144
            if len(blob) < pos + 4:
                continue
            raw, _ = aligned_bytes(blob, pos)
            if not raw:
                continue
            label = raw.decode("utf8")
            if "\0" in label:
                raise ValueError("unexpected UI layout")
            scope = "sdk" if ns.startswith("MiHoYo.SDK") else "ui"
            db.execute(
                "INSERT INTO ui_labels VALUES (?,?,?,?,?,?)",
                (label, kind, scope, src, pid, offset + pos + 4),
            )


def structures(db, cfg):
    # Адреса разрешаются только после загрузки ResourceManager.
    allowed = cfg.get("dialogue_sources", {})
    seen = set()
    for name, fmt, src, pid, body in db.execute("SELECT name,format,source,path_id,content FROM texts"):
        uid = f"{src}#{pid}"
        if uid in allowed:
            if db.execute("SELECT 1 FROM translations WHERE source=? AND path_id=?", (src, pid)).fetchone():
                raise ValueError("SDK dictionary cannot be a dialogue source")
            paths = db.execute(
                "SELECT resource FROM resource_paths WHERE source=? AND path_id=?", (src, pid)
            )
            if any(
                row[0].split("/")[0] in ("language", "region", "browser", "config", "js", "perf")
                for row in paths
            ):
                raise ValueError("service resource")
            fmt = allowed[uid]
            if fmt not in ("CSV", "TSV", "JSON"):
                raise ValueError("unsupported dialogue format")
            seen.add(uid)
        if fmt not in ("CSV", "TSV", "JSON"):
            continue
        value = parse_table(body, fmt)
        if parse_table(serialize_table(value, fmt), fmt) != value:
            raise ValueError("table roundtrip")
        for pointer, rank, n, width, kind in arrays(value):
            db.execute(
                "INSERT INTO structures VALUES (?,?,?,?,?,?,?,?)",
                (name, kind, pointer, rank, n, width, src, pid),
            )
        if uid in allowed:
            rows = dialogue_rows(value, fmt)
            if not rows:
                raise ValueError("no dialogue data")
            db.executemany(
                "INSERT INTO dialogue_lines VALUES (?,?,?,?,?,?,?,?)",
                [
                    (line, speaker, ident, locale, nxt, i, src, pid)
                    for i, ident, speaker, line, locale, nxt in rows
                ],
            )
    if set(allowed) != seen:
        raise ValueError("unresolved dialogue sources")
