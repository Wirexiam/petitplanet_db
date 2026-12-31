"""Сборка Petit Planet DB из локальной установки. Запуск без сети."""

import argparse
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from ppdb import content, localization, localization_audit, scraper
from ppdb.config import HOME, settings
from ppdb.export import SECTIONS, export, index_and_write
from ppdb.importer import populate
from ppdb.storage import create, history, validate


def build(cfg):
    database = HOME / "PetitPlanet.sqlite"
    payload = HOME / "data.js"
    original = None
    if database.exists():
        backup = HOME / "backups" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup.mkdir(parents=True)
        for file in (database, payload):
            if file.exists():
                shutil.copy2(file, backup / file.name)
        original = backup / database.name
    dest = HOME / "generated" / "images"
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HOME, prefix="stage-") as tmp:
        staged = Path(tmp) / database.name
        js = Path(tmp) / payload.name
        db = create(staged)
        try:
            release = populate(db, cfg, dest)
            history(db, original, release)
            content.snapshot(db, "01 · Исходные данные")
            scraper.structures(db, cfg)
            scraper.ui_fields(db, cfg["client"] / "PetitPlanet_Data", release[2])
            content.snapshot(db, "02 · Текст и структуры Unity")
            content.import_voice(db, cfg, release[0])
            content.snapshot(db, "03 · Двойное распознавание")
            content.import_review(db, cfg, release[0])
            content.snapshot(db, "04 · Персонажи и сюжет")
            content.import_review(db, cfg, release[0], objects=True)
            content.snapshot(db, "05 · Названия и свойства")
            print("Локализация и языковые пакеты", flush=True)
            localization_audit.audit(db, cfg)
            localization.official(db, cfg, release[0])
            localization.derived(db, cfg, release[0])
            content.snapshot(db, "06 · Письменная локализация")
            if cfg.get("listening_samples"):
                content.listening_samples(db, cfg, HOME / "generated" / "speech")
                db.execute("INSERT INTO build VALUES ('listening_samples','1','local review')")
            index_and_write(db, js)
            validate(db)
            db.commit()
        finally:
            db.close()
        os.replace(staged, database)
        try:
            os.replace(js, payload)
        except OSError:
            if original:
                shutil.copy2(original, database)
            raise
    print("Готово", release)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=HOME / "config.local.json")
    parser.add_argument("--export", nargs="*", choices=list(SECTIONS), metavar="TABLE")
    args = parser.parse_args()
    if args.export is None:
        build(settings(args.config))
    else:
        export(HOME / "PetitPlanet.sqlite", HOME / "exports", args.export or SECTIONS)
