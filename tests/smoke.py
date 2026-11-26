"""Exercise both routes with deterministic, original test fixtures."""
import argparse
import io
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave

from capsulearena_export.client_resources import build_resource_pack


def files_under(root: Path) -> dict:
    return {p.relative_to(root): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def verify_archive_scope(root: Path) -> None:
    from PIL import Image

    client = root / "synthetic client"
    client.mkdir()
    image = io.BytesIO()
    Image.new("RGBA", (2, 2), (17, 34, 51, 128)).save(image, "PNG")
    png = image.getvalue()

    def chunk(data: bytes) -> bytes:
        return struct.pack("<II", 0, 0) + data.ljust(512, bytes(1))

    protected = bytes((249, 248, 1, 2))
    archive = client / "GPackData.zpk"
    archive.write_bytes(chunk(png) + chunk(protected))
    identity = {
        "version": 1, "source": "self-authored test", "archive_bytes": 1040, "chunk_bytes": 512,
        "media": {
            "texture:test": [0, 1, len(png), hashlib.sha256(png).hexdigest(), "png"],
            "table:blocked": [1, 1, len(protected), hashlib.sha256(protected).hexdigest(), "gdt"],
        },
    }
    profile = root / "synthetic-profile.json"
    profile.write_text(json.dumps(identity), encoding="utf-8")
    result = root / "decoded-image-pack"
    build_resource_pack(client, result, "demo", "demo", ["texture:test"], profile)
    assert (result / "pack.mcmeta").is_file()
    with Image.open(result / "assets/demo/textures/demo/test.png") as decoded:
        assert decoded.getpixel((0, 0)) == (17, 34, 51, 128)

    blocked = root / "blocked-table-pack"
    try:
        build_resource_pack(client, blocked, "demo", "demo", ["table:blocked"], profile)
    except ValueError as error:
        assert "outside the compatible profile" in str(error)
    else:
        raise AssertionError("non-media member accepted")
    assert not blocked.exists()

    archive.write_bytes(chunk(png[:-1] + bytes((png[-1] ^ 1,))) + chunk(protected))
    broken = root / "changed-media-pack"
    try:
        build_resource_pack(client, broken, "demo", "demo", ["texture:test"], profile)
    except ValueError as error:
        assert "digest differs" in str(error)
    else:
        raise AssertionError("changed media accepted")
    assert not (broken / "pack.mcmeta").exists()


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--framework", required=True, type=Path)
    args = cli.parse_args()
    framework = args.framework.resolve(strict=True)
    with TemporaryDirectory(prefix="sdcraft exporter smoke ") as temporary:
        root = Path(temporary)
        verify_archive_scope(root)
        source = root / "prepared assets"
        engine = source / "assets/demo/demo"
        for directory in ("units", "animations", "runtime"):
            (engine / directory).mkdir(parents=True)
        identity = source / "content-identity.json"
        identity.write_text(json.dumps({
            "format": "capsule-arena-content-identity", "version": 1,
            "namespace": "demo", "root": "demo", "contentMod": "demo_content",
            "researchPrefix": "demo-",
        }), encoding="utf-8")
        (engine / "units/42.json").write_text('{"name":"Synthetic test actor"}', encoding="utf-8")
        (engine / "runtime/test_table.json").write_text('{"items":[{"id":42}]}', encoding="utf-8")
        wav = source / "test_tone.zsd"
        with wave.open(str(wav), "wb") as stream:
            stream.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            stream.writeframes(b"\x00\x00\x00\x10\x00\x00\x00\xf0" * 16)

        launch = [sys.executable, "-B", "-m", "capsulearena_export"]
        common = ["--framework", str(framework), "--license", "CC0-1.0"]
        audio = root / "audio resources"
        pack = root / "play pack"
        before = files_under(source)
        pack_args = ["pack", *common, "--source", str(source), "--output", str(pack)]
        audio_args = ["audio", *common, "--identity", str(identity), "--sample", str(wav)]
        subprocess.run([*launch, *pack_args], check=True)
        subprocess.run([*launch, *audio_args, "--output", str(audio)], check=True)
        assert files_under(source) == before
        assert json.loads((pack / "export-report.json").read_bytes())["units"] == 1
        assert (pack / "content-identity.json").read_bytes() == identity.read_bytes()
        report = json.loads((audio / "conversion-report.json").read_bytes())
        [asset] = report["assets"]
        assert asset["inputSha256"] == before[wav.relative_to(source)]
        assert asset["event"] == "demo:demo.sfx.test_tone" and asset["frames"] == 64
        assert (audio / asset["asset"]).read_bytes().startswith(b"CCAU")
        assert (audio / "pack.mcmeta").is_file()

        raw_table = engine / "runtime/encoded-sample.gdt"
        raw_table.write_bytes(bytes((249, 248, 1, 2)))
        blocked_pack = root / "blocked prepared source"
        refusal = subprocess.run([
            *launch, "pack", *common, "--source", str(source), "--output", str(blocked_pack),
        ], capture_output=True)
        assert refusal.returncode != 0 and not blocked_pack.exists()
        raw_table.unlink()

        saved = files_under(pack)
        refusal = subprocess.run([*launch, *pack_args], capture_output=True)
        assert refusal.returncode != 0 and files_under(pack) == saved

        unsupported = root / "unsupported.zsd"
        unsupported.write_bytes(b"ID3" + bytes(20))
        rejected_audio = root / "rejected audio"
        refusal = subprocess.run([
            *launch, "audio", *common, "--identity", str(identity),
            "--sample", str(unsupported), "--output", str(rejected_audio),
        ], capture_output=True)
        assert refusal.returncode != 0 and not rejected_audio.exists()
        print("PASS direct media allowlist, hash refusal, prepared pack validation, and PCM resource export")


if __name__ == "__main__":
    main()
