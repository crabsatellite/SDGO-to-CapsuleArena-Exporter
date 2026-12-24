"""Match music export with generated tones."""
import io
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
import wave

from capsulearena_export.match_music import write_match_music


def tone(path: Path, period: int) -> None:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setnchannels(1); output.setsampwidth(2); output.setframerate(22050)
        output.writeframes(b"".join(struct.pack("<h", 6000 if i // period % 2 else -6000) for i in range(6000)))
    path.write_bytes(buffer.getvalue())


class MatchMusicTest(unittest.TestCase):
    PLAN = {"schemaVersion": 1, "room": "music/lobby.wav", "result": "music/end.wav", "battle": "plain", "fadeInMs": 1000,
            "maps": {"plain": {"main": "music/field.wav", "ambient": "music/wind.wav"}, "sea": {"main": "music/field.wav"}},
            "placements": {"demo:ocean": "sea"}}

    def export(self, **changes):
        with TemporaryDirectory() as directory:
            client = (Path(directory) / "client").resolve()
            (client / "music").mkdir(parents=True)
            for index, name in enumerate(("lobby", "end", "field", "wind")):
                tone(client / f"music/{name}.wav", 20 + index * 9)
            tone(client.parent / "outside.wav", 30)
            plan = client.parent / "plan.json"
            plan.write_text(json.dumps({**self.PLAN, **changes}), encoding="utf-8")
            out = client.parent / "pack"
            write_match_music(client, out, plan, "demo", "arena")
            files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
            for file in files:
                if file.endswith(".ogg"):
                    self.assertTrue((out / file).read_bytes().startswith(b"OggS"))
            return files, *(json.loads((out / "assets/demo" / name).read_text(encoding="utf-8"))
                            for name in ("sounds.json", "arena/presentation/match.json"))

    def test_writes_streamed_tracks_and_the_presentation(self):
        files, sounds, match = self.export()
        self.assertEqual(4, sum(file.endswith(".ogg") for file in files))
        self.assertNotIn("pack.json", files)
        self.assertTrue(all(event["sounds"][0]["stream"] for event in sounds.values()))
        self.assertEqual({"room": "demo:arena.bgm.lobby", "result": "demo:arena.bgm.end", "battle": "plain", "fadeInMs": 1000,
                          "fadeOutMs": 0, "placements": {"demo:ocean": "sea"},
                          "maps": {"plain": {"main": "demo:arena.bgm.field", "ambient": "demo:arena.bgm.wind"},
                                   "sea": {"main": "demo:arena.bgm.field"}}}, match["music"])
        self.assertEqual({"schemaVersion", "music"}, match.keys())

    def test_refuses_bad_plans(self):
        for change in ({"schemaVersion": 2}, {"battle": "moon"}, {"fadeInMs": -1}, {"room": "../outside.wav"},
                       {"placements": {"demo:ocean": "moon"}}, {"unknown": 1}):
            with self.subTest(change), self.assertRaises(ValueError):
                self.export(**change)


if __name__ == "__main__":
    unittest.main()
