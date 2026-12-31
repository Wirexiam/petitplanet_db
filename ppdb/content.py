"""Импорт результатов локальной ASR. Произнесённые имена и говорящие проверяются отдельно."""

import hashlib
import json
import re

from ppdb.storage import readonly


def normalize(s):
    return " ".join(re.findall(r"[a-z0-9]+", s.lower()))


def agreement(a, b):
    # Оба результата без подсказок. Одинаковый текст не гарантирует точность распознавания.
    key = normalize(a[0])
    words = key.split()
    return (
        key == normalize(b[0])
        and 5 <= len(words) <= 90
        and len(set(words)) >= 4
        and min(a[1], b[1]) >= -0.45
        and max(a[2], b[2]) <= 0.2
        and not re.search(r"\b(.{3,}?)\s+\1\s+\1\b", key)
        and not re.search(r"\b(subscribe|subtitles|watching this video)\b", key)
    )


def snapshot(db, stage):
    def count(query):
        return db.execute(query).fetchone()[0]

    def distinct(kind):
        return count("SELECT count(DISTINCT subject) FROM content_evidence WHERE kind='" + kind + "'")

    lines = count("SELECT count(*) FROM speech_lines")
    direct = count("SELECT count(*) FROM dialogue_lines")
    speakers = {s for (s,) in db.execute("SELECT DISTINCT speaker FROM dialogue_lines")}
    # В обзоре считаются только проверенные самоидентификации, не обращения к собеседнику.
    speakers.update(
        s for (s,) in db.execute("SELECT DISTINCT subject FROM content_evidence WHERE kind='self'")
    )
    links = count("""SELECT count(*) FROM (SELECT DISTINCT e.subject,v.sha256 FROM content_evidence e
      JOIN voice_readings v USING(path,offset) WHERE e.kind='self')""")
    # Строка TextMap сама по себе может быть подписью. Для реплики нужен явный контекст.
    explicit = db.execute("""SELECT DISTINCT collection,locale,text_id,speaker_id FROM localized_lines l
      WHERE text IS NOT NULL AND (speaker_id IS NOT NULL OR line_id IS NOT NULL)
      AND NOT EXISTS (SELECT 1 FROM dialogue_lines d WHERE d.source||'#'||d.path_id=l.collection
                       AND d.line_id=l.text_id)""").fetchall()
    extra = len({r[:3] for r in explicit})
    for *_, speaker in explicit:
        if speaker is not None:
            speakers.add(speaker)
            links += 1
    metrics = [
        lines + direct + extra,
        len(speakers),
        links + direct,
        count("SELECT count(DISTINCT subject) FROM corroborated_claims"),
        distinct("name"),
        distinct("image"),
        distinct("story"),
    ]
    db.execute("INSERT INTO coverage VALUES (?,?,?,?,?,?,?,?)", (stage, *metrics))
    return metrics


def import_voice(db, cfg, revision):
    source = cfg.get("voice_results")
    if not source:
        return
    cache = readonly(source)
    try:
        version = cache.execute("PRAGMA user_version").fetchone()[0]
        if version != 0 or source.name != f"voice-{revision}.sqlite":
            raise ValueError("wrong voice cache")
        rows = cache.execute("""SELECT a.path,a.id,a.offset,a.bytes,a.file_sha,a.clip_sha,a.samples,
          a.model_sha,b.model_sha,a.transcript,a.score,a.silence,b.transcript,b.score,b.silence
          FROM recognition a JOIN recognition b USING(path,id,offset,bytes,file_sha,clip_sha,samples)
          WHERE a.model='tiny' AND b.model='small' ORDER BY a.path,a.offset""")
        models = {}
        n = 0
        for path, ident, off, size, file_sha, clip_sha, samples, tiny, small, *results in rows:
            if tiny == small:
                raise ValueError("identical models")
            for key, sha in (("tiny", tiny), ("small", small)):
                if models.setdefault(key, sha) != sha:
                    raise ValueError("mixed models")
            match = db.execute(
                """SELECT 1 FROM media m JOIN files f USING(path)
              JOIN audio_headers a USING(path,offset,kind,id,language)
              WHERE m.path=? AND m.id=? AND m.offset=? AND m.bytes=? AND f.sha256=? AND m.kind='external'
              AND m.path GLOB '*/English(US)/External_US_*.pck' AND a.channels=1 AND a.codec=12353""",
                (path, ident, off, size, file_sha),
            ).fetchone()
            if not match:
                raise ValueError("unmatched audio")
            with (cfg["client"] / path).open("rb") as f:
                f.seek(off)
                blob = f.read(size)
            if hashlib.sha256(blob).hexdigest() != clip_sha:
                raise ValueError("voice clip digest mismatch")
            a, b = results[:3], results[3:]
            same = agreement(a, b)
            db.execute(
                "INSERT INTO voice_readings VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    b[0],
                    a[0],
                    int(same),
                    b[1],
                    a[1],
                    max(a[2], b[2]),
                    path,
                    ident,
                    off,
                    size,
                    clip_sha,
                    samples,
                    "verify",
                ),
            )
            if same:
                db.execute(
                    """INSERT INTO speech_lines VALUES (?,?,?,?,?,?,?,?,?)
                  ON CONFLICT DO NOTHING""",
                    (b[0], path, ident, off, size, clip_sha, samples, "verify", normalize(b[0])),
                )
            n += 1
        if not n or n * 2 != cache.execute("SELECT count(*) FROM recognition").fetchone()[0]:
            raise ValueError("incomplete model pairs")
        db.executemany("INSERT INTO voice_models VALUES (?,?)", models.items())
    finally:
        cache.close()


def import_review(db, cfg, revision, *, objects=False):
    source = cfg.get("voice_review")
    if not source:
        return
    notes = json.loads(source.read_bytes())
    if notes["revision"] != revision:
        raise ValueError("wrong review revision")
    for entry in notes["evidence"]:
        if (entry["kind"] in ("name", "item")) != objects:
            continue
        target = db.execute(
            "SELECT path,offset,bytes FROM voice_readings WHERE id=? AND sha256=?",
            (entry["id"], entry["sha256"]),
        ).fetchall()
        if len(target) != 1:
            raise ValueError("missing clip")
        for key in ("subject", "label", "description"):
            if not isinstance(entry.get(key), str) or not entry[key].strip():
                raise ValueError("missing review text")
        path, off, size = target[0]
        with (cfg["client"] / path).open("rb") as f:
            f.seek(off)
            if hashlib.sha256(f.read(size)).hexdigest() != entry["sha256"]:
                raise ValueError("clip digest")
        if entry["kind"] not in ("self", "story", "mention", "name", "item"):
            raise ValueError("review kind")
        if entry["kind"] == "self":
            readings = db.execute(
                "SELECT transcript,alternative FROM voice_readings WHERE path=? AND offset=?", (path, off)
            ).fetchone()
            intro = r"\b(?:i m|i am|my name is) " + re.escape(normalize(entry["subject"])) + r"\b"
            if not all(re.search(intro, normalize(line)) for line in readings):
                raise ValueError("speaker not corroborated")
        db.execute(
            "INSERT INTO content_evidence VALUES (?,?,?,?,?,?,?)",
            (
                entry["subject"],
                entry["kind"],
                entry["label"],
                entry["description"],
                path,
                off,
                "verify" if entry["kind"] in ("item", "self", "mention") else "mention",
            ),
        )
        if entry["kind"] != "item":
            continue
        if type(entry.get("value")) is not int or any(
            not isinstance(entry.get(k), str) or not entry[k].strip() for k in ("attribute", "unit")
        ):
            raise ValueError("invalid numeric claim")
        db.execute(
            "INSERT INTO item_claims VALUES (?,?,?,?,?,?,'verify','item')",
            (entry["subject"], entry["attribute"], entry["value"], entry["unit"], path, off),
        )


def listening_samples(db, cfg, directory):
    """Только отобранные при разборе реплики. Никакой массовой выгрузки звука."""
    import wave

    from ppdb.voice import decode

    for path, off, size, digest in db.execute("""SELECT DISTINCT v.path,v.offset,v.bytes,v.sha256
          FROM content_evidence e JOIN voice_readings v USING(path,offset)"""):
        with (cfg["client"] / path).open("rb") as f:
            f.seek(off)
            raw = f.read(size)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("audio mismatch")
        pcm = decode(raw)
        directory.mkdir(parents=True, exist_ok=True)
        with wave.open(str(directory / (digest + ".wav")), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes((pcm.clip(-1, 1) * 32767).astype("<i2").tobytes())
