"""Prepare local collectibles for the Capsule Arena bootstrap catalog."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess

from .client_resources import build_resource_pack


MANIFEST = "capsulearena-collectibles.json"
TOKEN = re.compile(r"[a-z0-9_][a-z0-9_.-]*")


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf8"))


def seal(pack: Path, catalog: dict) -> None:
    catalog["files"] = {
        path.relative_to(pack).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(pack.rglob("*")) if path.is_file() and path.name != MANIFEST
    }
    write_json(pack / MANIFEST, catalog)


def write_jukebox_pack(client: Path, pack: Path, playlist: Path, namespace: str, license_label: str) -> None:
    rows = json.loads(playlist.read_bytes())
    if not isinstance(rows, list) or not rows or not TOKEN.fullmatch(namespace):
        raise ValueError("A namespace and a non-empty playlist array are required")
    ids = set()
    for row in rows:
        if (not isinstance(row, dict) or not TOKEN.fullmatch(row.get("id", "")) or row["id"] in ids
                or not re.fullmatch(r"audio:[a-z0-9_.-]+", row.get("audio", ""))
                or not isinstance(row.get("title"), str) or not row["title"].strip()):
            raise ValueError("Playlist rows require distinct id, verified audio and a title")
        if type(row.get("comparator", 0)) is not int or not 0 <= row.get("comparator", 0) <= 15:
            raise ValueError("Comparator output must be from 0 through 15")
        ids.add(row["id"])
    probe = shutil.which("ffprobe")
    if probe is None:
        raise ValueError("ffprobe is required to measure the exported tracks")
    build_resource_pack(client, pack, namespace, "jukebox", list(dict.fromkeys(row["audio"] for row in rows)))
    sounds, lang, records = {}, {}, []
    for row in rows:
        name, title = row["id"], row["title"]
        stem = row["audio"].split(":", 1)[1]
        recording = pack / "assets" / namespace / "sounds" / "original_sd" / (stem + ".ogg")
        result = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration",
                                 "-of", "default=noprint_wrappers=1:nokey=1", str(recording)],
                                capture_output=True, text=True, check=True, timeout=15,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        duration = float(result.stdout.strip())
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError(f"Invalid duration for {name}")
        clip = f"{namespace}:original_sd/{stem}"
        item, event = f"{namespace}:{name}", f"{namespace}:jukebox.{name}"
        sounds[f"jukebox.{name}"] = {"sounds": [{"name": clip, "stream": True}]}
        lang[f"item.{namespace}.{name}"] = title
        records.append({"id": item, "song": item, "sound": event})
        write_json(pack / "data" / namespace / "jukebox_song" / (name + ".json"),
                   {"sound_event": event, "description": {"text": title}, "length_in_seconds": duration,
                    "comparator_output": row.get("comparator", 0)})
        write_json(pack / "assets" / namespace / "models/item" / (name + ".json"),
                   {"parent": "minecraft:item/generated", "textures": {"layer0": "minecraft:item/music_disc_13"}})
    write_json(pack / "assets" / namespace / "sounds.json", sounds)
    write_json(pack / "assets" / namespace / "lang/en_us.json", lang)
    write_json(pack / "data/minecraft/tags/item/music_discs.json", {"values": [row["id"] for row in records]})
    write_json(pack / "pack.mcmeta", {"pack": {"pack_format": 34, "supported_formats": [34, 48],
                                               "description": "Capsule Arena Jukebox"}})
    seal(pack, {"schemaVersion": 1, "licenseDeclaration": license_label, "records": records})


def package_prepared(source: Path, pack: Path, license_label: str) -> None:
    catalog = json.loads((source / MANIFEST).read_bytes())
    if catalog.get("schemaVersion") != 1 or not (catalog.get("figures") or catalog.get("records")):
        raise ValueError("Expected a prepared collectible pack with schemaVersion 1")
    for root in ("assets", "data"):
        for path in sorted((source / root).rglob("*")):
            if path.is_symlink() or not path.resolve().is_relative_to(source):
                raise ValueError(f"Asset leaves the prepared folder: {path}")
            if path.is_dir():
                continue
            if not path.name.endswith((".json", ".json.gz", ".png", ".png.mcmeta", ".ogg")):
                raise ValueError(f"Use prepared Minecraft media: {path}")
            output = pack / path.relative_to(source)
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, output)
    write_json(pack / "pack.mcmeta", {"pack": {"pack_format": 34, "supported_formats": [34, 48],
                                               "description": "Capsule Arena Collectibles"}})
    catalog["licenseDeclaration"] = license_label
    seal(pack, catalog)
