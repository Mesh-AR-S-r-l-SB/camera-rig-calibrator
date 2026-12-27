"""Archivio delle camere calibrate del rig (cameras.yaml).

Formato: `version` e `cameras`, un dizionario nome -> dati della camera:
`source` e `resolution`, più, dopo la calibrazione, i campi camera_info di ROS,
`rms` e `calibrated_at`. La calibrazione estrinseca aggiunge a ogni camera
inclusa `extrinsics`, con il proprio `rms`.
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml

VERSION = 1


def default_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share"
    return Path(base) / "Mesh AR" / "cameras.yaml"


def resolution(entry: dict) -> tuple[int, int]:
    """Risoluzione richiesta alla camera, (0, 0) = automatica."""
    width, height = entry.get("resolution") or (entry.get("image_width") or 0,
                                                entry.get("image_height") or 0)
    return int(width), int(height)


def status(entry: dict) -> str:
    """Il primo passo mancante, o l'errore dell'ultimo completato."""
    if "camera_matrix" not in entry:
        return "Da calibrare"
    if _resolution_changed(entry):
        return "Da ricalibrare"
    if "extrinsics" in entry:
        label, rms = "Calibrata", entry["extrinsics"].get("rms")
    else:
        label, rms = "Intrinseci", entry.get("rms")
    return label if rms is None else f"{label} · {rms:.2f} px"


def status_detail(entry: dict) -> str:
    """Spiegazione estesa dello stato, per il tooltip."""
    if "camera_matrix" not in entry:
        return ""
    if _resolution_changed(entry):
        return "Risoluzione cambiata"
    errors = [("Intrinseci", entry.get("rms")),
              ("Estrinseci", entry.get("extrinsics", {}).get("rms"))]
    return " · ".join(f"{label} {rms:.2f} px" for label, rms in errors if rms is not None)


def _resolution_changed(entry: dict) -> bool:
    size = (entry.get("image_width"), entry.get("image_height"))
    return all(resolution(entry)) and resolution(entry) != size


def _setup(entry: dict) -> tuple:
    """Ciò da cui dipende la posa: se cambia, gli estrinseci non valgono più."""
    return str(entry.get("source", "0")), resolution(entry), entry.get("calibrated_at")


def load(path: Path) -> dict:
    """Contenuto del file; un rig vuoto se non esiste, ValueError se non è leggibile."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"version": VERSION, "cameras": {}}
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"{path} non è uno YAML valido:\n{exc}") from exc
    if data is None:
        data = {"version": VERSION}
    cameras = data.get("cameras", {}) if isinstance(data, dict) else None
    if not isinstance(cameras, dict) or data.get("version") != VERSION \
            or not all(isinstance(c, dict) for c in cameras.values()):
        raise ValueError(f"{path} non è un file di camere (versione {VERSION})")
    data["cameras"] = {str(k): c for k, c in cameras.items()}
    return data


def save(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(yaml.safe_dump(data, sort_keys=False, default_flow_style=None,
                                  allow_unicode=True), encoding="utf-8")
    os.replace(tmp, path)  # atomico: il file non resta mai a metà


# Il file viene riletto a ogni modifica, per non perdere quelle fatte nel frattempo.
def put_camera(path: Path, name: str, entry: dict, old: str | None = None):
    """Aggiunge o aggiorna una camera; con `old` la rinomina, mantenendone la posizione."""
    data = load(path)
    cameras = data["cameras"]
    previous = cameras.get(name if old is None else old)
    if previous is not None and _setup(previous) != _setup(entry):
        entry = {k: v for k, v in entry.items() if k != "extrinsics"}
    if old is not None and old != name:
        if name in cameras:
            raise ValueError(f"La camera «{name}» esiste già")
        data["cameras"] = {name if k == old else k: c for k, c in cameras.items()}
        if "camera_name" in entry:
            entry = {**entry, "camera_name": name}
    data["cameras"][name] = entry
    save(path, data)


def remove_camera(path: Path, name: str):
    data = load(path)
    if data["cameras"].pop(name, None) is not None:
        save(path, data)
