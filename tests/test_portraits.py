"""Test the item export with synthetic atlas sheets and prepared catalog rows."""

import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
from capsulearena_export.portraits import write_portraits
from capsulearena_export.__main__ import export_pack


class Portraits(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.packs = self.root / "first"
        self.extra = self.root / "extra"
        file = self.packs / "resources/assets/test/textures/page.png"
        file.parent.mkdir(parents=True)
        Image.new("RGBA", (64, 48), (50, 160, 200, 255)).save(file)
        self.digest = hashlib.sha256(file.read_bytes()).hexdigest()
        self.base = self.packs / "table/tables/world-catalog/01.ctable.json"
        self.install(self.base, 7, "catalog/", "main")
        self.install(self.extra / "other/extension.ctable.json", 8, "", "custom")
        self.out = self.root / "output"

    def install(self, file, uid, prefix, key):
        def row(path, ident, value):
            return dict(table="world-catalog.json", path=[path], key=ident, value=value)

        uv = dict(left=0.25, top=-1 / 48, right=0.75, bottom=0.5)
        frame = dict(texturePath=key, uv=uv)
        records = [
            row(
                "entries",
                None,
                dict(unitId=uid, nonzeroNodeFlagSpritePath=key, legacyDefaultPortrait=uid == 8),
            ),
            row("sprites", prefix + key, dict(frames=[frame])),
            row(
                "textures",
                key,
                dict(resource="test:textures/page.png", width=64, height=48, sha256=self.digest),
            ),
        ]
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(dict(rows=records)), encoding="utf-8")

    def test_untinted_models_and_atlas(self):
        stale = self.extra / "old/assets/capsulearena/models/item/mech_head_models/mech_7.json"
        stale.parent.mkdir(parents=True)
        stale.write_text("{}", encoding="utf-8")
        report = write_portraits([self.packs, self.extra], self.out)
        self.assertEqual(report, {"items": 2, "sheets": 1, "catalogDefaults": [8]})
        root = self.out / "assets/capsulearena/models/item"
        for uid in (7, 8):
            model = json.loads((root / f"mech_{uid}.json").read_bytes())
            self.assertEqual(model["textures"]["portrait"], f"capsulearena:catalog/mech_{uid}")
            self.assertNotIn("tintindex", model["elements"][0]["faces"]["south"])
            self.assertEqual(model["elements"][0]["faces"]["south"]["uv"], [0, 0, 16, 12])
        self.assertEqual((root / "mech_7.json").read_bytes(), (root / "unit_spawner.json").read_bytes())
        self.assertEqual(
            (root / "mech_7.json").read_bytes(), (root / "mech_head_models/mech_7.json").read_bytes()
        )
        [sheet] = json.loads((self.out / "assets/minecraft/atlases/blocks.json").read_bytes())["sources"]
        self.assertEqual((sheet["type"], sheet["resource"]), ("minecraft:unstitch", "test:page"))
        self.assertEqual(len(sheet["regions"]), 2)
        self.assertEqual(sheet["regions"][0]["x"], 16)
        self.assertFalse(list(self.out.rglob("*.png")))
        with self.assertRaises(FileExistsError):
            write_portraits([self.packs], self.out)

    def test_invalid_source_fails_before_output(self):
        for before, after in [
            (self.digest, "00" * 32),
            ("page.png", "../page.png"),
            ("page.png", "absent.png"),
            ('"right": 0.75', '"right": 0.25'),
        ]:
            original = self.base.read_text(encoding="utf-8")
            self.assertIn(before, original)
            self.base.write_text(original.replace(before, after), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "item 7"):
                write_portraits([self.packs], self.out)
            self.assertFalse(self.out.exists())
            self.base.write_text(original, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            write_portraits([self.packs, self.packs], self.out)
        self.assertEqual(write_portraits([], self.out, optional=True), {"items": 0})
        self.assertFalse(self.out.exists())

    def test_pack_adds_models_before_verification(self):
        from shutil import copytree

        src = self.root / "source"
        (src / "assets").mkdir(parents=True)
        (src / "content-identity.json").write_text(
            json.dumps(
                {
                    "format": "capsule-arena-content-identity",
                    "version": 1,
                    "namespace": "test",
                    "root": "test",
                }
            ),
            encoding="utf-8",
        )
        framework = self.root / "framework"
        framework.mkdir()

        def convert(_, task, *args):
            if task == "exportPlayPacks":
                copytree(self.packs, Path(args[1].split("=", 1)[1]))
            else:
                self.assertEqual(task, "verifyPlayPacks")
                staging = Path(args[0].split("=", 1)[1])
                self.assertTrue((staging / "zz_catalog_portraits/pack.mcmeta").exists())

        with patch("capsulearena_export.__main__.run_framework", side_effect=convert) as runner:
            export_pack(framework, src, self.out, "self-authored")
            self.assertEqual(runner.call_count, 2)
        self.assertTrue((self.out / "zz_catalog_portraits/pack.mcmeta").is_file())
