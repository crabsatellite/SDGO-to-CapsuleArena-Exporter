"""Prepare the generated ZIP, folder overlay and hash-qualified Minecraft test assets."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from capsulearena_export.__main__ import export_client

ZIP_NAMESPACE = "sdgocraft"
FOLDER_NAMESPACE = "exporter_folder_probe"
FOLDER = "exporter-folder-probe"


def file_sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def describe(stage: Path) -> None:
    archive = stage / "exporter-live.zip"
    folder = stage / "folder-root" / FOLDER
    samples = []
    targets = (
        ("texture", ZIP_NAMESPACE, "textures/sdgo/1870.png", None),
        ("texture", ZIP_NAMESPACE, "textures/sdgo/0875.png", None),
        ("audio", ZIP_NAMESPACE, "sounds/original_sd/0006.ogg", "sdgo.sfx.0006"),
        ("audio", ZIP_NAMESPACE, "sounds/original_sd/0103.ogg", "sdgo.sfx.0103"),
        ("texture", FOLDER_NAMESPACE, "textures/sdgo/1406.png", None),
        ("audio", FOLDER_NAMESPACE, "sounds/original_sd/0103.ogg", "sdgo.sfx.0103"),
    )
    with ZipFile(archive) as pack:
        report = json.loads(pack.read("export-report.json"))
        for kind, namespace, path, event in targets:
            relative = f"assets/{namespace}/{path}"
            from_zip = namespace == ZIP_NAMESPACE
            raw = pack.read(relative) if from_zip else (folder / relative).read_bytes()
            row = {
                "kind": kind, "pack": f"file/{archive.name}" if from_zip else f"capsulearena/content/{FOLDER}",
                "resource": f"{namespace}:{path}", "sha256": hashlib.sha256(raw).hexdigest(),
            }
            if event:
                row["event"] = f"{namespace}:{event}"
            samples.append(row)
    (stage / "probe-assets.json").write_text(json.dumps({
        "zipSha256": file_sha(archive), "exported": report["exported"], "assets": samples,
    }, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=Path)
    parser.add_argument("--stage", required=True, type=Path)
    parser.add_argument("--describe-only", action="store_true", help="bind assets from an already generated stage")
    args = parser.parse_args()
    stage = args.stage.resolve()
    if not args.describe_only:
        if args.client is None:
            parser.error("--client is required to generate the stage")
        stage.mkdir()
        export_client(args.client, stage / "exporter-live.zip", None, [])
        identity = stage / "folder-identity.json"
        identity.write_text(json.dumps({
            "format": "capsule-arena-content-identity", "version": 1,
            "namespace": FOLDER_NAMESPACE, "root": "sdgo", "contentMod": "exporter_folder_probe_content",
            "researchPrefix": "exporter-",
        }), encoding="utf-8")
        (stage / "folder-root").mkdir()
        export_client(args.client, stage / "folder-root" / FOLDER, identity, ["texture:1406", "audio:0103"])
    describe(stage)


if __name__ == "__main__":
    main()
