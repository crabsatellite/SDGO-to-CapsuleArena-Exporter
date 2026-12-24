"""Convert local client music into the match presentation read by the Capsule Arena room mod."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil

from .client_resources import MAX_MEDIA_BYTES, write_sound

TRACK_NAME = re.compile(r"[a-z0-9_][a-z0-9_.-]*")
DIMENSION = re.compile(r"[a-z0-9_.-]+:[a-z0-9_./-]+")
MAX_FADE_MS = 60_000


def _object(value: object, name: str, required: set[str], optional: set[str] = frozenset()) -> dict:
    if not isinstance(value, dict) or not required <= value.keys() <= required | set(optional):
        raise ValueError(f"The music plan needs {name} with {sorted(required)}")
    return value


def write_match_music(client: Path, staging: Path, plan_path: Path, namespace: str, root: str) -> dict:
    plan = _object(json.loads(plan_path.read_text(encoding="utf-8-sig")), "an object",
                   {"schemaVersion", "room", "result", "battle", "maps"}, {"fadeInMs", "fadeOutMs", "placements"})
    if plan["schemaVersion"] != 1:
        raise ValueError("Unsupported music plan version")
    fades = {key: plan.get(key, 0) for key in ("fadeInMs", "fadeOutMs")}
    if any(type(ms) is not int or not 0 <= ms <= MAX_FADE_MS for ms in fades.values()):
        raise ValueError(f"Fade times are whole milliseconds up to {MAX_FADE_MS}")
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise ValueError("FFmpeg with libvorbis is required for match music")

    events: dict[str, dict] = {}
    sources: dict[str, str] = {}
    names: dict[str, Path] = {}
    assets = staging / "assets" / namespace

    def track(value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("Name each track by its file path inside the client")
        source = (client / value).resolve(strict=True)
        if not source.is_relative_to(client) or source.suffix.lower() not in {".mp3", ".wav"}:
            raise ValueError(f"Select an MP3 or WAVE file inside the client: {value}")
        name = source.stem.lower()
        if not TRACK_NAME.fullmatch(name) or names.setdefault(name, source) != source:
            raise ValueError(f"Invalid or duplicate track name: {name}")
        event = f"{root}.bgm.{name}"
        if event not in events:
            if source.stat().st_size > MAX_MEDIA_BYTES:
                raise ValueError(f"Track is too large: {value}")
            raw = source.read_bytes()
            write_sound(raw, "mp3" if source.suffix.lower() == ".mp3" else "wave", ffmpeg,
                        assets / "sounds" / root / "bgm" / f"{name}.ogg")
            events[event] = {"category": "music", "sounds": [{"name": f"{namespace}:{root}/bgm/{name}", "stream": True}]}
            sources[name] = hashlib.sha256(raw).hexdigest()
        return f"{namespace}:{event}"

    if not isinstance(plan["maps"], dict) or not plan["maps"]:
        raise ValueError("The music plan needs at least one map")
    placements = plan.get("placements", {})
    if (not isinstance(placements, dict) or any(not DIMENSION.fullmatch(key) for key in placements)
            or not {plan["battle"], *placements.values()} <= plan["maps"].keys()):
        raise ValueError("battle and placements must name maps from the plan")
    maps = {name: {role: track(value) for role, value in _object(row, f"map {name}", {"main"}, {"ambient"}).items()}
            for name, row in plan["maps"].items()}
    music = {"room": track(plan["room"]), "result": track(plan["result"]), "battle": plan["battle"], **fades,
             "maps": maps, "placements": placements}

    def write(path: Path, value: object) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    write(assets / "sounds.json", events)
    write(assets / root / "presentation" / "match.json", {"schemaVersion": 1, "music": music})
    write(staging / "pack.mcmeta", {"pack": {"pack_format": 34, "description": "Match music for Capsule Arena"}})
    report = {"format": "capsule-arena-match-presentation", "version": 1, "tracks": sources, "maps": len(maps)}
    write(staging / "export-report.json", report)
    return report
