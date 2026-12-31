"""Локальный эксперимент на монофонических записях External_US. Запуск python -m ppdb.transcribe."""

import argparse
import hashlib
import os
import sqlite3
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from ppdb.config import HOME, settings
from ppdb.storage import readonly
from ppdb.voice import decode


def features(job):
    from faster_whisper.audio import pad_or_trim
    from faster_whisper.feature_extractor import FeatureExtractor

    root, record = job
    path, _, offset, size, _ = record
    src = (root / path).resolve(strict=True)
    if not src.is_relative_to(root) or not 0 < size <= 8_000_000:
        raise ValueError("voice record bounds")
    with src.open("rb") as f:
        f.seek(offset)
        b = f.read(size)
    pcm = decode(b)
    if not 1600 <= len(pcm) <= 480000:
        raise ValueError("voice duration")
    return hashlib.sha256(b).hexdigest(), len(pcm), pad_or_trim(FeatureExtractor()(pcm), 3000)


def recognise(engine, batch):
    from faster_whisper.tokenizer import Tokenizer

    tok = Tokenizer(engine.hf_tokenizer, engine.model.is_multilingual, task="transcribe", language="en")
    prompt = engine.get_prompt(tok, [], without_timestamps=True)
    results = engine.model.generate(
        engine.encode(batch),
        [prompt] * len(batch),
        beam_size=1,
        max_length=128,
        return_scores=True,
        return_no_speech_prob=True,
        suppress_blank=True,
        suppress_tokens=[-1],
    )
    return [(tok.decode(r.sequences_ids[0]).strip(), r.scores[0], r.no_speech_prob) for r in results]


def models(cfg):
    files = {}
    for name in ("tiny", "small"):
        path = Path(cfg["voice_models"][name])
        if not path.is_dir() or not all(
            (path / f).is_file() for f in ("tokenizer.json", "model.bin", "config.json")
        ):
            raise ValueError("expected local CTranslate2 model")
        files[name] = hashlib.sha256((path / "model.bin").read_bytes()).hexdigest()
    if files["tiny"] == files["small"]:
        raise ValueError("models must differ")
    return files


def run(cfg, args):
    import numpy as np
    from faster_whisper import WhisperModel

    if args.batch < 1 or args.workers < 1 or (args.limit is not None and args.limit < 1):
        raise ValueError("positive batch, workers and limit required")
    hashes = models(cfg)
    db = readonly(HOME / "PetitPlanet.sqlite")
    rev = db.execute("select value from build where key='revision'").fetchone()[0]
    jobs = db.execute("""SELECT m.path,m.id,m.offset,m.bytes,f.sha256 FROM media m
      JOIN audio_headers a USING(path,offset,id,kind,language) JOIN files f ON f.path=m.path
      WHERE m.kind='external' AND a.channels=1 AND a.codec=12353 AND m.path GLOB '*/English(US)/External_US_*.pck'
      ORDER BY m.path,m.offset""").fetchall()
    db.close()
    dest = HOME / "generated" / "control"
    dest.mkdir(exist_ok=True, parents=True)
    out = sqlite3.connect(dest / f"voice-{rev}.sqlite")
    out.execute("""CREATE TABLE IF NOT EXISTS recognition(
        path TEXT,id TEXT,offset INTEGER,bytes INTEGER,file_sha TEXT,clip_sha TEXT,samples INTEGER,
        model TEXT,model_sha TEXT,transcript TEXT,score REAL,silence REAL,
        PRIMARY KEY(file_sha,offset,model))""")
    done = {
        (sha, off, name, h)
        for sha, off, name, h in out.execute("SELECT file_sha,offset,model,model_sha FROM recognition")
    }
    jobs = [j for j in jobs if not all((j[4], j[2], m, h) in done for m, h in hashes.items())][: args.limit]
    print("Remaining", len(jobs), flush=True)
    if not jobs:
        out.close()
        return
    engines = [
        WhisperModel(
            str(cfg["voice_models"][name]),
            device=args.device,
            compute_type="float16" if args.device == "cuda" else "int8",
            local_files_only=True,
        )
        for name in hashes
    ]
    t = time.monotonic()
    with ProcessPoolExecutor(max_workers=args.workers) as workers:

        def submit(start):
            return [
                (j, workers.submit(features, (cfg["client"], j))) for j in jobs[start : start + args.batch]
            ]

        pending = submit(0)
        for start in range(0, len(jobs), args.batch):
            current = pending
            pending = submit(start + args.batch)
            batch = [future.result() for _, future in current]
            x = np.stack([r[2] for r in batch])
            for (name, sha), engine in zip(hashes.items(), engines, strict=True):
                values = recognise(engine, x)
                out.executemany(
                    "INSERT OR REPLACE INTO recognition VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    [
                        (*j, clip, n, name, sha, *rec)
                        for (j, _), (clip, n, _), rec in zip(current, batch, values, strict=True)
                    ],
                )
            out.commit()
            if start % (args.batch * 10) == 0 or not pending:
                print(start + len(batch), round(time.monotonic() - t, 1), flush=True)
    out.close()


if __name__ == "__main__":
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=HOME / "config.local.json")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--batch", type=int, default=24)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    run(settings(args.config), args)
