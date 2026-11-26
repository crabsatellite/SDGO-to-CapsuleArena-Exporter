"""Export locally supplied original SD resources to the SD Craft formats."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

REPO = Path(__file__).resolve().parents[1]
CONVERTER = ":legacy-model-converter:"
TOKEN = re.compile(r"[a-z0-9_][a-z0-9_.-]*")


def run_framework(framework: Path, task: str, *properties: str) -> None:
    runner = framework / ".minecraft-mod-testing/minecraft_mod_testing.py"
    if not runner.is_file() or not (framework / "tools/legacy-model-converter/build.gradle").is_file():
        raise ValueError("Select the SD Craft checkout with its managed pack converter")
    subprocess.run([
        sys.executable, str(runner), "--project", str(framework), "gradle", "--",
        CONVERTER + task, *properties, "--console=plain",
    ], cwd=framework, check=True)


def new_output(output: Path, *inputs: Path) -> Path:
    output = output.parent.resolve(strict=True) / output.name
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if any(output.is_relative_to(path) for path in (REPO, *inputs)):
        raise ValueError("Choose a local output outside the checkouts and the source tree")
    return output


def publish(staging: Path, output: Path) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    staging.rename(output)


def content_identity(path: Path) -> tuple[str, str]:
    with path.open(encoding="utf-8-sig") as stream:
        value = json.load(stream)
    if not isinstance(value, dict) or value.get("format") != "capsule-arena-content-identity" or value.get("version") != 1:
        raise ValueError("Unsupported SD Craft content identity")
    namespace, root = value.get("namespace"), value.get("root")
    if not all(isinstance(part, str) and TOKEN.fullmatch(part) for part in (namespace, root)):
        raise ValueError("Invalid namespace or media root in the content identity")
    return namespace, root


def export_pack(framework: Path, source: Path, output: Path, license_label: str) -> None:
    framework, source = framework.resolve(strict=True), source.resolve(strict=True)
    identity = source / "content-identity.json"
    content_identity(identity)
    if not (source / "assets").is_dir():
        raise ValueError("Supply the prepared local content tree with its assets folder")
    output = new_output(output, framework, source)
    with TemporaryDirectory(prefix=".sdcraft-pack-", dir=output.parent) as temporary:
        staging = Path(temporary) / "collection"
        run_framework(
            framework, "exportPlayPacks", f"-PunitPackContentRoot={source}",
            f"-PunitPackOutput={staging}", f"-PunitPackLicense={license_label}",
        )
        run_framework(
            framework, "verifyPlayPacks", f"-PserverPacks={staging}",
            f"-PcontentIdentity={identity}",
        )
        publish(staging, output)


def export_audio(framework: Path, identity: Path, samples: list[Path], output: Path, license_label: str) -> None:
    framework, identity = framework.resolve(strict=True), identity.resolve(strict=True)
    namespace, root = content_identity(identity)
    output = new_output(output, framework)
    inputs = []
    names = set()
    for sample in samples:
        name = sample.stem.lower()
        sample = sample.resolve(strict=True)
        if sample.suffix.lower() not in {".wav", ".zsd"} or not sample.is_file() or not TOKEN.fullmatch(name):
            raise ValueError(f"Select an extracted .wav or .zsd sample with a valid asset name: {sample}")
        if name in names:
            raise ValueError(f"Duplicate sound name: {name}")
        names.add(name)
        with sample.open("rb") as stream:
            header = stream.read(12)
            if header[:4] != b"RIFF" or header[8:12] != b"WAVE":
                raise ValueError(f"Select an open PCM WAVE carrier: {sample}")
            stream.seek(0)
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        inputs.append({
            "input": str(sample), "sha256": digest, "id": f"{namespace}:audio/{name}",
            "event": f"{namespace}:{root}.sfx.{name}",
        })

    with TemporaryDirectory(prefix=".sdcraft-audio-", dir=output.parent) as temporary:
        working = Path(temporary)
        recipe = working / "recipe.json"
        recipe.write_text(json.dumps({
            "schemaVersion": 1, "licenseDeclaration": license_label, "inputs": inputs,
        }), encoding="utf-8")
        staging = working / "resources"
        run_framework(
            framework, "importAudioPack", f"-PaudioImportRecipe={recipe}",
            f"-PaudioImportOutput={staging}",
        )
        if not (staging / "pack.mcmeta").is_file():
            raise RuntimeError("Framework audio conversion did not complete")
        publish(staging, output)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("pack", help="compile and verify a prepared source tree")
    audio = commands.add_parser("audio", help="convert extracted PCM WAVE carriers")
    for command in (pack, audio):
        command.add_argument("--framework", required=True, type=Path)
        command.add_argument("--output", required=True, type=Path)
        command.add_argument("--license", required=True, help="license or permission declaration for the input")
    pack.add_argument("--source", required=True, type=Path, help="prepared original SD content tree")
    audio.add_argument("--identity", required=True, type=Path, help="SD Craft content-identity.json")
    audio.add_argument("--sample", required=True, type=Path, action="append", help="an extracted .wav or WAVE .zsd")
    args = cli.parse_args()
    try:
        if args.command == "pack":
            export_pack(args.framework, args.source, args.output, args.license)
        else:
            export_audio(args.framework, args.identity, args.sample, args.output, args.license)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        cli.exit(1, f"Export failed: {error}\n")
    print(f"SD Craft export: {args.output}")


if __name__ == "__main__":
    main()
