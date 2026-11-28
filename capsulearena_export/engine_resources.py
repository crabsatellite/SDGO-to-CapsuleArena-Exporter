"""Read the resources the client program names for its own engine events and interface.

The compatibility profile lists, for one verified client program, each role's resource-name
string by virtual address and the instructions that read it. The exporter reads every name from
the user's own program, checks that each listed instruction still refers to that string, and
measures each named interface texture in the client archive. The result is the engine resource
table the Capsule Arena content tables are built from; the program is only read, never run.
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import re
import struct

from .client_resources import PROFILE as MEDIA_PROFILE, read_member

PROFILE = Path(__file__).with_name("profiles") / "ultimate-repack-1.2-engine.json"
MAX_NAME_BYTES = 64
READER_WINDOW = 12  # an x86 instruction is at most 15 bytes; its address operand starts within 12
GROUPS = {
    # group -> (archive folder, extension)
    "sounds": ("sdrs", "zsd"),
    "effects": ("fxrs", "zfx"),
    "models": ("mdrs", "mod"),
    "textures": ("txrs", "txr"),
    "panels": ("uirs", "uir"),
}
ROLE = re.compile(r"[a-z][A-Za-z0-9]*")
ADDRESS = re.compile(r"0x[0-9A-F]{8}")


class ProgramImage:
    """Section mapping of a 32-bit PE image, enough to read its initialised data."""

    def __init__(self, data: bytes):
        if data[:2] != b"MZ":
            raise ValueError("The client program is not a PE image")
        header = struct.unpack_from("<I", data, 0x3C)[0]
        if data[header:header + 4] != b"PE\0\0":
            raise ValueError("The client program has no PE header")
        sections, optional_size = struct.unpack_from("<H12xH", data, header + 6)
        optional = header + 24
        if struct.unpack_from("<H", data, optional)[0] != 0x10B:
            raise ValueError("The client program is not a 32-bit image")
        self.base = struct.unpack_from("<I", data, optional + 28)[0]
        self.data = data
        self.sections = []
        table = optional + optional_size
        for index in range(sections):
            virtual_size, virtual_address, raw_size, raw_pointer = struct.unpack_from(
                "<IIII", data, table + index * 40 + 8)
            self.sections.append((virtual_address, max(virtual_size, raw_size), raw_size, raw_pointer))

    def read(self, address: int, size: int) -> bytes:
        relative = address - self.base
        for virtual_address, span, raw_size, raw_pointer in self.sections:
            if virtual_address <= relative < virtual_address + span:
                offset = relative - virtual_address
                if offset + size > raw_size:
                    raise ValueError(f"0x{address:08X} lies outside the program's stored bytes")
                return self.data[raw_pointer + offset:raw_pointer + offset + size]
        raise ValueError(f"0x{address:08X} lies outside the program's sections")

    def name(self, address: int) -> str:
        """A NUL-terminated name: UTF-16LE (as the client stores them) or single-byte ASCII."""
        raw = self.read(address, MAX_NAME_BYTES)
        if len(raw) > 1 and raw[0] and not raw[1]:
            units = struct.unpack(f"<{len(raw) // 2}H", raw)
            end = units.index(0) if 0 in units else -1
            text = "".join(map(chr, units[:end])) if end > 0 else ""
        else:
            end = raw.find(0)
            text = raw[:end].decode("ascii", "replace") if end > 0 else ""
        if not text or not text.isascii():
            raise ValueError(f"No resource name at 0x{address:08X}")
        return text


def address(text: str) -> int:
    if not isinstance(text, str) or not ADDRESS.fullmatch(text):
        raise ValueError(f"Invalid address in the engine profile: {text!r}")
    return int(text, 16)


def texture_size(archive, catalogue: dict, name: str, chunk_bytes: int, chunks: int) -> list[int]:
    from PIL import Image

    stem = re.split(r"[\\/]", name)[-1].rsplit(".", 1)[0]
    entry = catalogue.get(f"texture:{stem}")
    if entry is None:
        raise ValueError(f"{name} is not a texture of the compatible media profile")
    raw = read_member(archive, entry, chunk_bytes, chunks)
    if raw.startswith(b"ZOATEX1\0"):
        raw = raw[12:]
    with Image.open(io.BytesIO(raw)) as image:
        return list(image.size)


def read_engine_resources(client: Path, profile_path: Path = PROFILE, media_path: Path = MEDIA_PROFILE) -> dict:
    profile_bytes = profile_path.read_bytes()
    profile = json.loads(profile_bytes)
    if profile.get("version") != 1:
        raise ValueError("Unsupported engine resource profile")
    program = profile["program"]
    path = client / program["file"]
    data = path.read_bytes()
    if len(data) != program["bytes"] or hashlib.sha256(data).hexdigest() != program["sha256"]:
        raise ValueError("Select the client whose program matches the engine resource profile")
    image = ProgramImage(data)
    table = {group: {} for group in GROUPS}
    sources = {group: {} for group in GROUPS}
    for group, roles in profile["resources"].items():
        if group not in GROUPS:
            raise ValueError(f"Unknown resource group in the engine profile: {group}")
        folder, extension = GROUPS[group]
        pattern = re.compile(rf"{folder}[\\/][0-9]{{4}}\.{extension}", re.IGNORECASE)
        for role, entry in roles.items():
            if not ROLE.fullmatch(role):
                raise ValueError(f"Invalid role in the engine profile: {role}")
            string = address(entry["string"])
            name = image.name(string)
            if not pattern.fullmatch(name):
                raise ValueError(f"{group}/{role}: 0x{string:08X} holds no {folder} resource name")
            operand = struct.pack("<I", string)
            for reader in entry["readers"]:
                if operand not in image.read(address(reader), READER_WINDOW):
                    raise ValueError(f"{group}/{role}: {reader} does not refer to 0x{string:08X}")
            table[group][role] = name
            sources[group][role] = {"string": entry["string"], "readers": list(entry["readers"])}

    media_bytes = media_path.read_bytes()
    media = json.loads(media_bytes)
    archive_path = client / "GPackData.zpk"
    before = archive_path.stat()
    chunk_bytes = media["chunk_bytes"]
    if before.st_size != media["archive_bytes"] or before.st_size % (chunk_bytes + 8):
        raise ValueError("Select the compatible client archive")
    sizes = {}
    with archive_path.open("rb") as archive:
        for name in sorted(set(table["textures"].values())):
            sizes[name] = texture_size(archive, media["media"], name, chunk_bytes, before.st_size // (chunk_bytes + 8))
    after = archive_path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError("The client archive changed during export")
    return {
        "format": "capsule-arena-engine-resources", "version": 1,
        "source": profile["source"],
        "program": {"file": program["file"], "bytes": program["bytes"], "sha256": program["sha256"]},
        "profileSha256": hashlib.sha256(profile_bytes).hexdigest(),
        "mediaProfileSha256": hashlib.sha256(media_bytes).hexdigest(),
        **table,
        "textureSizes": sizes,
        "sources": sources,
    }
