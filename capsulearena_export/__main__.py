"""Export locally supplied original SD resources to the Capsule Arena formats."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from .portraits import write_portraits
from .client_resources import build_resource_pack, zip_resource_pack
from .collectibles import package_prepared, write_jukebox_pack
from .match_music import write_match_music
from .engine_resources import read_engine_resources

REPO = Path(__file__).resolve().parents[1]
CONVERTER = ":legacy-model-converter:"
TOKEN = re.compile(r"[a-z0-9_][a-z0-9_.-]*")
UNSUPPORTED_RAW_INPUTS = {".gdt", ".zdx", ".zpk", ".exe", ".dll"}


def run_framework(framework: Path, task: str, *properties: str) -> None:
    converter = framework / "tools/legacy-model-converter/build.gradle"
    runner = framework / ".minecraft-mod-testing/minecraft_mod_testing.py"
    wrapper = framework / "gradle/wrapper/gradle-wrapper.jar"
    if not converter.is_file() or not (runner.is_file() or wrapper.is_file()):
        raise ValueError("Select the Capsule Arena checkout with its Gradle pack converter")

    if runner.is_file():
        command = [sys.executable, str(runner), "--project", str(framework), "gradle", "--"]
    else:
        java_name = "java.exe" if os.name == "nt" else "java"
        java_home = os.environ.get("JAVA_HOME")
        java = str(Path(java_home) / "bin" / java_name) if java_home else java_name
        command = [java, "-classpath", str(wrapper), "org.gradle.wrapper.GradleWrapperMain"]
    subprocess.run([
        *command, CONVERTER + task, *properties, "--console=plain",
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
        raise ValueError("Unsupported Capsule Arena content identity")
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
    for tree in (source / "assets", source / "data"):
        for file in tree.rglob("*"):
            if file.suffix.lower() in UNSUPPORTED_RAW_INPUTS and file.is_file():
                raise ValueError(f"Prepared content contains a raw client or table file: {file.relative_to(source)}")
    output = new_output(output, framework, source)
    with TemporaryDirectory(prefix=".capsulearena-pack-", dir=output.parent) as temporary:
        staging = Path(temporary) / "collection"
        run_framework(
            framework, "exportPlayPacks", f"-PunitPackContentRoot={source}",
            f"-PunitPackOutput={staging}", f"-PunitPackLicense={license_label}",
        )
        write_portraits([staging], staging / "zz_catalog_portraits", optional=True)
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

    with TemporaryDirectory(prefix=".capsulearena-audio-", dir=output.parent) as temporary:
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


def export_client(client: Path, output: Path, identity: Path | None, selection: list[str]) -> dict:
    client = client.resolve(strict=True)
    output = new_output(output, client)
    namespace, root = content_identity(identity.resolve(strict=True)) if identity else ("sdgocraft", "sdgo")
    with TemporaryDirectory(prefix=".capsulearena-client-", dir=output.parent) as temporary:
        work = Path(temporary)
        resources = work / "resources"
        report = build_resource_pack(client, resources, namespace, root, selection)
        if output.suffix.lower() == ".zip":
            payload = work / "resources.zip"
            zip_resource_pack(resources, payload)
        else:
            payload = resources
        publish(payload, output)
    return report


def export_engine(client: Path, output: Path) -> dict:
    """Write the engine resource table read from the client's own program and archive."""
    client = client.resolve(strict=True)
    output = new_output(output, client)
    table = read_engine_resources(client)
    with TemporaryDirectory(prefix=".capsulearena-engine-", dir=output.parent) as temporary:
        staging = Path(temporary) / "engine-resources.json"
        staging.write_text(json.dumps(table, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
        publish(staging, output)
    return table


def export_ai(framework: Path, program: Path, output: Path, pack_id: str, license_label: str,
              navigation_mesh: Path | None = None) -> None:
    """Import prepared protocol data only; raw client/script recovery is out of scope."""
    framework, program = framework.resolve(strict=True), program.resolve(strict=True)
    inputs = [framework, program.parent]
    mesh_arguments = []
    if navigation_mesh is not None:
        navigation_mesh = navigation_mesh.resolve(strict=True)
        inputs.append(navigation_mesh.parent)
        mesh_arguments.append(f"-PaiNavigationMesh={navigation_mesh}")
    output = new_output(output, *inputs)
    with TemporaryDirectory(prefix=".capsulearena-ai-", dir=output.parent) as temporary:
        staging = Path(temporary) / "ai-pack"
        run_framework(framework, "importScriptAiPack", f"-PaiProgram={program}",
                      f"-PaiPackOutput={staging}", f"-PaiPackId={pack_id}", f"-PaiPackLicense={license_label}",
                      *mesh_arguments)
        publish(staging, output)


def export_map_starts(framework: Path, documents: Path, output: Path, pack_id: str,
                      license_label: str) -> None:
    """Package externally prepared map poses and placements."""
    framework, documents = framework.resolve(strict=True), documents.resolve(strict=True)
    output = new_output(output, framework, documents)
    with TemporaryDirectory(prefix=".capsulearena-map-", dir=output.parent) as temporary:
        staging = Path(temporary) / "map-start-pack"
        run_framework(framework, "importMapStartPack", f"-PmapStartDocuments={documents}",
                      f"-PmapStartOutput={staging}", f"-PmapStartPackId={pack_id}",
                      f"-PmapStartLicense={license_label}")
        publish(staging, output)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    icons = commands.add_parser("portraits", help="reference existing 2D catalog frames for all mech items")
    icons.add_argument("--packs", required=True, action="append", type=Path, help="play pack root in load order")
    icons.add_argument("--output", required=True, type=Path, help="new resource pack directory")
    pack = commands.add_parser("pack", help="compile and verify a prepared source tree")
    audio = commands.add_parser("audio", help="convert extracted PCM WAVE carriers")
    ai = commands.add_parser("ai", help="validate and package an already prepared script AI protocol document")
    starts = commands.add_parser("map-starts", help="package prepared map starts, transports and placed destructible supports")
    for command in (pack, audio, ai, starts):
        command.add_argument("--framework", required=True, type=Path)
        command.add_argument("--output", required=True, type=Path)
        command.add_argument("--license", required=True, help="license or permission declaration for the input")
    pack.add_argument("--source", required=True, type=Path, help="prepared original SD content tree")
    audio.add_argument("--identity", required=True, type=Path, help="Capsule Arena content-identity.json")
    audio.add_argument("--sample", required=True, type=Path, action="append", help="an extracted .wav or WAVE .zsd")
    ai.add_argument("--program", required=True, type=Path, help="prepared combatcontent:script-ai/1 host-data JSON")
    ai.add_argument("--id", required=True, help="protocol pack identity")
    ai.add_argument("--navigation-mesh", type=Path, help="prepared combatcontent:navigation-mesh/1 host-data JSON")
    starts.add_argument("--documents", required=True, type=Path, help="directory of prepared map host-data JSON documents")
    starts.add_argument("--id", required=True, help="protocol pack identity")
    client = commands.add_parser("client", help="convert compatible local client media into a Minecraft resource pack")
    client.add_argument("--client", required=True, type=Path, help="client directory containing GPackData.zpk")
    client.add_argument("--output", required=True, type=Path, help="new .zip or resource pack directory")
    client.add_argument("--identity", type=Path, help="optional alternate Capsule Arena content identity")
    client.add_argument("--select", action="append", default=[], help="restrict to one texture:<name> or audio:<name>")
    engine = commands.add_parser("engine", help="read the resources the client program names for its engine and interface")
    engine.add_argument("--client", required=True, type=Path, help="client directory containing its program and GPackData.zpk")
    engine.add_argument("--output", required=True, type=Path, help="new engine resource table (.json)")
    jukebox = commands.add_parser("jukebox", help="export a playable jukebox pack from verified local client audio")
    jukebox.add_argument("--client", type=Path, required=True)
    jukebox.add_argument("--playlist", type=Path, required=True)
    jukebox.add_argument("--namespace", required=True)
    music = commands.add_parser("match-music", help="convert local client music for rooms, battles and results")
    music.add_argument("--client", type=Path, required=True)
    music.add_argument("--plan", type=Path, required=True, help="track assignment JSON, see docs/match-music.md")
    music.add_argument("--output", type=Path, required=True, help="new resource pack directory")
    music.add_argument("--identity", type=Path, help="optional alternate Capsule Arena content identity")
    collectibles = commands.add_parser("collectibles", help="package prepared frozen figures and jukebox resources")
    collectibles.add_argument("--prepared", type=Path, required=True)
    for command in (jukebox, collectibles):
        command.add_argument("--output", type=Path, required=True)
        command.add_argument("--license", required=True)
    args = cli.parse_args()
    try:
        if args.command == "pack":
            export_pack(args.framework, args.source, args.output, args.license)
        elif args.command == "portraits":
            roots = [path.resolve(strict=True) for path in args.packs]
            output = new_output(args.output, *roots)
            with TemporaryDirectory(prefix=".capsulearena-icons-", dir=output.parent) as directory:
                staging = Path(directory) / "pack"
                report = write_portraits(roots, staging)
                publish(staging, output)
                print(json.dumps(report, sort_keys=True))
        elif args.command == "audio":
            export_audio(args.framework, args.identity, args.sample, args.output, args.license)
        elif args.command == "ai":
            export_ai(args.framework,args.program,args.output,args.id,args.license,args.navigation_mesh)
        elif args.command == "map-starts":
            export_map_starts(args.framework, args.documents, args.output, args.id, args.license)
        elif args.command == "engine":
            table = export_engine(args.client, args.output)
            print(json.dumps({group: len(table[group]) for group in ("sounds", "effects", "models", "textures", "panels")},
                             sort_keys=True))
        elif args.command == "match-music":
            source = args.client.resolve(strict=True)
            namespace, root = content_identity(args.identity.resolve(strict=True)) if args.identity else ("sdgocraft", "sdgo")
            output = new_output(args.output, source)
            with TemporaryDirectory(prefix=".capsulearena-music-", dir=output.parent) as directory:
                staging = Path(directory) / "pack"
                report = write_match_music(source, staging, args.plan, namespace, root)
                publish(staging, output)
                print(json.dumps({"tracks": len(report["tracks"]), "maps": report["maps"]}, sort_keys=True))
        elif args.command in ("jukebox", "collectibles"):
            source = (args.client if args.command == "jukebox" else args.prepared).resolve(strict=True)
            output = new_output(args.output, source)
            with TemporaryDirectory(prefix=".capsulearena-collectibles-", dir=output.parent) as directory:
                staging = Path(directory) / "pack"
                if args.command == "jukebox":
                    write_jukebox_pack(source, staging, args.playlist, args.namespace, args.license)
                else:
                    package_prepared(source, staging, args.license)
                publish(staging, output)
        else:
            report = export_client(args.client, args.output, args.identity, args.select)
            print(json.dumps(report["exported"], sort_keys=True))
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        cli.exit(1, f"Export failed: {error}\n")
    print(f"Capsule Arena export: {args.output}")


if __name__ == "__main__":
    main()
