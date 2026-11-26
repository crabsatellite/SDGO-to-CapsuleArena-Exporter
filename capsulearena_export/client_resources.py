"""Build a Minecraft resource pack from the qualified media in a local client."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import zipfile
import zlib

PROFILE = Path(__file__).with_name("profiles") / "ultimate-repack-1.2-media.json"
MAX_MEDIA_BYTES = 128 * 1024 * 1024
MEDIA_ID = re.compile(r"(texture|audio):([a-z0-9_][a-z0-9_.-]*)")
IMAGE_FORMATS = {"png", "jpeg", "bmp", "dds", "tga"}


def read_member(archive, entry: list, chunk_bytes: int, chunk_total: int) -> bytes:
    """Read exactly the published length and authenticate the stored member."""
    chunk, chunks, size, digest, _codec = entry
    if not 1 <= size <= MAX_MEDIA_BYTES or chunks != (size + chunk_bytes - 1) // chunk_bytes:
        raise ValueError("Invalid size in the media compatibility profile")
    stride = chunk_bytes + 8
    packed = bytearray()
    seen = set()
    for _ in range(chunks):
        if not 0 <= chunk < chunk_total or chunk in seen:
            raise ValueError("Invalid chunk chain in the selected client")
        seen.add(chunk)
        archive.seek(chunk * stride)
        block = archive.read(stride)
        if len(block) != stride:
            raise ValueError("Truncated client archive")
        chunk = struct.unpack_from("<I", block)[0]
        packed.extend(block[8:])
    del packed[size:]
    if hashlib.sha256(packed).hexdigest() != digest:
        raise ValueError("Media digest differs from the supported client profile")

    if not packed.startswith(b"ZOAGZIP1"):
        return bytes(packed)
    if len(packed) < 22:
        raise ValueError("Truncated gzip media member")
    raw_size = struct.unpack_from("<I", packed, 8)[0]
    if raw_size > MAX_MEDIA_BYTES:
        raise ValueError("Client media exceeds the decoded size bound")
    decoder = zlib.decompressobj(31)
    raw = decoder.decompress(packed[12:], raw_size + 1)
    if len(raw) != raw_size or not decoder.eof or decoder.unused_data:
        raise ValueError("Compressed media length or wrapper differs")
    return raw


def write_texture(raw: bytes, codec: str, output: Path) -> None:
    from PIL import Image

    if raw.startswith(b"ZOATEX1\0"):
        raw = raw[12:]
    with Image.open(io.BytesIO(raw)) as image:
        if image.format is None or image.format.lower() != codec:
            raise ValueError("Source texture format differs from the profile")
        output.parent.mkdir(parents=True, exist_ok=True)
        image.convert("RGBA").save(output, format="PNG")


def write_sound(raw: bytes, codec: str, ffmpeg: str, output: Path) -> None:
    if codec == "wave":
        accepted = raw.startswith(b"RIFF") and raw[8:12] == b"WAVE"
    else:
        accepted = raw.startswith(b"ID3") or (len(raw) >= 4 and raw[0] == 0xff and (raw[1] & 0xe0) == 0xe0)
    if not accepted:
        raise ValueError("Source audio format differs from the profile")
    completed = subprocess.run([
        ffmpeg, "-nostdin", "-v", "error", "-f", "wav" if codec == "wave" else "mp3",
        "-i", "pipe:0", "-vn", "-map_metadata", "-1", "-c:a", "libvorbis", "-q:a", "5",
        "-f", "ogg", "pipe:1",
    ], input=raw, capture_output=True, timeout=45,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if completed.returncode or not completed.stdout.startswith(b"OggS"):
        reason = completed.stderr.decode("utf-8", "replace").strip()
        raise ValueError(f"Unable to convert the admitted audio to Ogg Vorbis: {reason}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(completed.stdout)


def build_resource_pack(
    client: Path, staging: Path, namespace: str, root: str, selection: list[str], profile_path: Path = PROFILE,
) -> dict:
    profile_bytes = profile_path.read_bytes()
    profile = json.loads(profile_bytes)
    archive_path = client / "GPackData.zpk"
    before = archive_path.stat()
    chunk_bytes = profile["chunk_bytes"]
    stride = chunk_bytes + 8
    if (profile["version"] != 1 or chunk_bytes != 512
            or before.st_size != profile["archive_bytes"] or before.st_size % stride):
        raise ValueError("Select the compatible Ultimate Repack v1.2 client")
    catalogue = profile["media"]
    selected = list(dict.fromkeys(selection)) if selection else list(catalogue)
    plan = []
    for resource in selected:
        name = MEDIA_ID.fullmatch(resource)
        if name is None or resource not in catalogue:
            raise ValueError(f"Media ID outside the compatible profile: {resource}")
        kind, stem = name.groups()
        codec = catalogue[resource][-1]
        if codec not in (IMAGE_FORMATS if kind == "texture" else {"wave", "mp3"}):
            raise ValueError(f"Unsupported media type in the compatibility profile: {resource}")
        plan.append((resource, kind, stem, codec))

    ffmpeg = shutil.which("ffmpeg") if any(kind == "audio" for _, kind, _, _ in plan) else None
    if ffmpeg is None and any(kind == "audio" for _, kind, _, _ in plan):
        raise ValueError("FFmpeg with libvorbis is required for audio resource output")
    staging.mkdir()
    assets = staging / "assets" / namespace
    sounds = {}
    counts = {"texture": 0, "audio": 0}
    with archive_path.open("rb") as archive:
        for resource, kind, stem, codec in plan:
            try:
                raw = read_member(archive, catalogue[resource], chunk_bytes, before.st_size // stride)
                if kind == "texture":
                    write_texture(raw, codec, assets / "textures" / root / f"{stem}.png")
                else:
                    write_sound(raw, codec, ffmpeg, assets / "sounds" / "original_sd" / f"{stem}.ogg")
                    sounds[f"{root}.sfx.{stem}"] = {
                        "replace": True, "sounds": [{"name": f"{namespace}:original_sd/{stem}"}],
                    }
            except (OSError, ValueError, zlib.error, subprocess.TimeoutExpired) as error:
                raise ValueError(f"{resource}: {error}") from error
            counts[kind] += 1
    after = archive_path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError("The client archive changed during export")
    if sounds:
        (assets / "sounds.json").write_text(json.dumps(sounds, indent=2) + "\n", encoding="utf-8")
    receipt = {
        "source": profile["source"], "profile_sha256": hashlib.sha256(profile_bytes).hexdigest(),
        "archive_bytes": before.st_size, "exported": counts, "selected": selection,
    }
    (staging / "export-report.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    (staging / "pack.mcmeta").write_text(json.dumps({
        "pack": {"pack_format": 34, "description": "Local original SD media for Capsule Arena"},
    }, indent=2) + "\n", encoding="utf-8")
    return receipt


def zip_resource_pack(folder: Path, output: Path) -> None:
    with zipfile.ZipFile(output, mode="x") as archive:
        for file in sorted(folder.rglob("*")):
            if file.is_file():
                archive.write(file, file.relative_to(folder).as_posix())
