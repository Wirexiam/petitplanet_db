import json
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]


def settings(path):
    path = Path(path).resolve()
    cfg = json.loads(path.read_bytes())
    for key in (
        "client",
        "sophon_manifest",
        "sophon_csv",
        "voice_results",
        "voice_review",
        "mt_input",
        "ocr_input",
    ):
        if cfg.get(key):
            cfg[key] = (path.parent / cfg[key]).resolve(strict=True)
    cfg["voice_models"] = {
        name: (path.parent / location).resolve() for name, location in cfg.get("voice_models", {}).items()
    }
    root = cfg["client"]
    if root == HOME or HOME.is_relative_to(root) or root.is_relative_to(HOME):
        raise ValueError("Храните клиент за пределами репозитория")
    data = root / "PetitPlanet_Data"
    names = set()
    for name in cfg["unity"]:
        p = (data / name).resolve(strict=True)
        if not p.is_relative_to(data) or p.name.lower() in names:
            raise ValueError("Некорректный путь Unity")
        names.add(p.name.lower())
    return cfg
