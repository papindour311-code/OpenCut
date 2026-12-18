"""End-to-end test: build dummy media with ffmpeg, render an episode, check the output."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import assemble


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True)


def probe(path, entries, stream):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries", entries,
         "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
class TestRender(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for d in ("clips", "voice", "music", "sfx"):
            (self.root / d).mkdir()
        # a landscape clip (must be cropped), a short clip (must be held), a still image
        ff("-f", "lavfi", "-i", "testsrc=size=1280x720:rate=24:duration=3", str(self.root / "clips/SH01.mp4"))
        ff("-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30:duration=1", str(self.root / "clips/SH02.mp4"))
        ff("-f", "lavfi", "-i", "color=c=navy:size=1080x1920", "-frames:v", "1", str(self.root / "clips/SH03.png"))
        ff("-f", "lavfi", "-i", "sine=frequency=440:duration=1.5", "-ac", "1", str(self.root / "voice/L01.wav"))
        ff("-f", "lavfi", "-i", "sine=frequency=110:duration=10", "-ac", "2", str(self.root / "music/M01.wav"))
        ff("-f", "lavfi", "-i", "sine=frequency=1500:duration=0.3", str(self.root / "sfx/HIT.wav"))
        self.edit = {
            "episode": "TEST",
            "output": "renders/TEST.mp4",
            "folders": {"video": "clips", "voice": "voice", "music": "music", "sfx": "sfx"},
            "shots": [
                {"id": "SH01", "file": "SH01.mp4", "duration": 2.0, "in": 0.5},
                {"id": "SH02", "file": "SH02.mp4", "duration": 2.5},
                {"id": "SH03", "file": "SH03.png", "duration": 1.5},
            ],
            "audio": [
                {"type": "music", "file": "M01.wav", "start": 0, "gain_db": -8, "fade_in": 0.5, "fade_out": 1},
                {"type": "voice", "id": "L01", "file": "L01.wav", "start": 1.0},
                {"type": "sfx", "file": "HIT.wav", "start": 5.5, "gain_db": -3},
            ],
        }
        self.edit_path = self.root / "TEST.json"
        self.edit_path.write_text(json.dumps(self.edit))

    def tearDown(self):
        self.tmp.cleanup()

    def test_render(self):
        self.assertEqual(assemble.main([str(self.edit_path)]), 0)
        out = self.root / "renders/TEST.mp4"
        self.assertTrue(out.exists())
        v = probe(out, "stream=width,height,r_frame_rate,codec_name", "v:0")["streams"][0]
        self.assertEqual((v["width"], v["height"], v["r_frame_rate"], v["codec_name"]), (1080, 1920, "30/1", "h264"))
        a = probe(out, "stream=codec_name,sample_rate,channels", "a:0")["streams"][0]
        self.assertEqual((a["codec_name"], a["sample_rate"], a["channels"]), ("aac", "48000", 2))
        dur = float(probe(out, "format=duration", "v:0")["format"]["duration"])
        self.assertAlmostEqual(dur, 6.0, delta=0.15)

    def test_check_reports_missing_file(self):
        self.edit["shots"][0]["file"] = "nope.mp4"
        self.edit_path.write_text(json.dumps(self.edit))
        self.assertEqual(assemble.main([str(self.edit_path), "--check"]), 1)

    def test_no_audio_renders_silence(self):
        self.edit["audio"] = []
        self.edit_path.write_text(json.dumps(self.edit))
        self.assertEqual(assemble.main([str(self.edit_path)]), 0)

    def test_invalid_edit(self):
        self.edit["shots"][0]["duration"] = 0
        self.edit_path.write_text(json.dumps(self.edit))
        self.assertEqual(assemble.main([str(self.edit_path), "--check"]), 1)


if __name__ == "__main__":
    unittest.main()
