"""Reference catalog frames in the block atlas without duplicating any pixel data."""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
from PIL import Image


def _write(file: Path, data: dict) -> None:
    file.parent.mkdir(exist_ok=True, parents=True)
    with file.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(data, separators=(",", ":"), sort_keys=True) + "\n")


def _axis(a: float, b: float, size: int) -> tuple[int, int, float, float]:
    # Some edge frames start one texel outside the sheet. Keep the visible UVs
    # while extending the atlas allocation to a mipmap-friendly size.
    x, y = [min(size, max(0, round(float(n) * size))) for n in (a, b)]
    if y <= x:
        raise ValueError(f"Invalid portrait span {a}, {b} in {size}")
    length = min(size, math.ceil((y - x) / 16) * 16)
    # A few small sheets have no padding at all. Use the centered inner
    # area only when losing at most one fourteenth per edge, so an odd-sized
    # thumbnail does not lower the shared atlas mip level.
    if size == length and size % 16 and (size % 16) * 7 <= size:
        length -= size % 16
    start = max(0, min(size - length, (x + y - length) // 2))
    x, y = max(start, x), min(start + length, y)
    return start, length, (x - start) * 16 / length, (y - start) * 16 / length


def _catalog(roots: list[Path]):
    sprites, textures, entries, defaults = {}, {}, {}, set()
    for root in roots:
        for file in sorted(root.glob("*/**/*.ctable.json")):
            if not file.resolve().is_relative_to(root.resolve()):
                raise ValueError("Catalog fragment outside its play pack root")
            raw = file.read_bytes()
            if b'"world-catalog.json"' not in raw:
                continue
            for row in json.loads(raw)["rows"]:
                if row["table"] != "world-catalog.json":
                    continue
                path, value = row["path"], row["value"]
                if path == ["entries"]:
                    uid = int(value["unitId"])
                    if uid <= 0 or uid in entries:
                        raise ValueError(f"Invalid or duplicate catalog id {uid}")
                    entries[uid] = value["nonzeroNodeFlagSpritePath"]
                    if value.get("legacyDefaultPortrait"):
                        defaults.add(uid)
                elif path == ["legacyDefaultPortraitUnitIds"]:
                    defaults.add(int(value))
                elif path in (["sprites"], ["textures"]):
                    target = sprites if path == ["sprites"] else textures
                    key = row["key"]
                    if target.setdefault(key, value) != value:
                        raise ValueError(f"Conflicting catalog record {key}")
    return entries, sprites, textures, defaults


def _resource(value: str, assets: list[Path], width: int, height: int) -> tuple[str, str]:
    match = re.fullmatch(r"([a-z0-9._-]+):textures/([a-z0-9_./-]+)\.png", value)
    if not match or any(s in {"", ".", ".."} for s in value.replace(":", "/").split("/")):
        raise ValueError(f"Invalid portrait texture {value}")
    namespace, name = match.groups()
    for root in reversed(assets):
        file = root / namespace / "textures" / (name + ".png")
        if file.is_file():
            if not file.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"External portrait texture {value}")
            with Image.open(file) as image:
                if image.format != "PNG" or image.size != (width, height):
                    raise ValueError(f"Incorrect dimensions or format for {value}")
            with file.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            return f"{namespace}:{name}", digest
    raise ValueError(f"Missing portrait texture {value}")


def _model(sprite: str, uv: list[float]) -> dict:
    # Untinted quads keep the original colours even with an item colour handler.
    u, v, s, t = uv
    return {
        "gui_light": "front",
        "display": {
            "ground": {"translation": [0, 2, 0], "scale": [0.5, 0.5, 0.5]},
            "thirdperson_righthand": {"translation": [0, 3, 1], "scale": [0.55, 0.55, 0.55]},
            "firstperson_righthand": {"rotation": [0, -90, 25], "scale": [0.68, 0.68, 0.68]},
        },
        "textures": {"portrait": sprite, "particle": sprite},
        "elements": [
            {
                "from": [0, 0, 7.99],
                "to": [16, 16, 8.01],
                "shade": False,
                "faces": {
                    "south": {"uv": uv, "texture": "#portrait"},
                    "north": {"uv": [s, v, u, t], "texture": "#portrait"},
                },
            }
        ],
    }


def write_portraits(roots: list[Path], output: Path, *, optional=False) -> dict:
    """Write a standalone resource pack for all registered catalog items."""
    entries, sprites, textures, defaults = _catalog(roots)
    if not entries:
        if optional:
            return {"items": 0}
        raise ValueError("No world catalog entries in the supplied play packs")
    assets = [path for root in roots for path in sorted(root.glob("*/assets")) if path.is_dir()]
    sheets, regions, models = {}, defaultdict(list), {}
    for uid, name in sorted(entries.items()):
        try:
            frame = sprites[name if name in sprites else "catalog/" + name]["frames"][0]
            texture = textures[frame["texturePath"]]
            width, height = int(texture["width"]), int(texture["height"])
            ref = texture["resource"]
            if ref not in sheets:
                sheets[ref] = (*_resource(ref, assets, width, height), width, height)
            resource, digest, w, h = sheets[ref]
            if texture.get("sha256", digest) != digest:
                raise ValueError(f"Catalog texture hash mismatch for {ref}")
            if (w, h) != (width, height):
                raise ValueError("Inconsistent atlas dimensions")
            uv = frame["uv"]
            x, dx, left, right = _axis(uv["left"], uv["right"], w)
            y, dy, top, bottom = _axis(uv["top"], uv["bottom"], h)
        except (KeyError, IndexError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Unusable portrait for item {uid}: {exc}") from exc
        sprite = f"capsulearena:catalog/mech_{uid}"
        regions[resource, w, h].append(dict(sprite=sprite, x=x, y=y, width=dx, height=dy))
        models[f"mech_{uid}"] = _model(sprite, [left, top, right, bottom])
    models["unit_spawner"] = models[f"mech_{next(iter(entries))}"]
    sources = [
        dict(type="minecraft:unstitch", resource=ref, divisor_x=w, divisor_y=h, regions=rows)
        for (ref, w, h), rows in sorted(regions.items())
    ]
    aliases = {
        file.stem
        for root in assets
        for file in (root / "capsulearena/models/item/mech_head_models").glob("*.json")
    }
    output.mkdir(parents=True)
    _write(
        output / "pack.mcmeta",
        {
            "pack": {
                "pack_format": 34,
                "supported_formats": [34, 48],
                "description": "Catalog item portraits",
            }
        },
    )
    _write(output / "assets/minecraft/atlases/blocks.json", {"sources": sources})
    for name, model in models.items():
        _write(output / "assets/capsulearena/models/item" / (name + ".json"), model)
        if name in aliases:
            _write(output / "assets/capsulearena/models/item/mech_head_models" / (name + ".json"), model)
    return {
        "items": len(entries),
        "sheets": len(sheets),
        "catalogDefaults": sorted(defaults & entries.keys()),
    }
