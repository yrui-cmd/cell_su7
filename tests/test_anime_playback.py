"""Regression coverage for recognition and the third SU7 presentation type."""

import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
if not (SCRIPTS / "render_anime_playback.py").is_file():
    SCRIPTS = HERE.parent / "plugins/cell_su7/skills/cell_su7/scripts"
sys.path.insert(0, str(SCRIPTS))

import receive_and_wake as receiver
import render_anime_playback as anime
import run_cell_su7 as selector
import run_from_image as image_entry


THREAD = "11111111-1111-4111-8111-111111111111"
VECTOR = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="4 6 120 160">
<rect x="27" y="28" width="70" height="93" rx="6" fill="#e9cffa" stroke="#5a316c" stroke-width="2"/>
<path d="M40 91 Q60 54 84 92 T67 113 Z" fill="#7ccabc" stroke="#5a316c" stroke-width="2"/>
<circle cx="62" cy="60" r="8" fill="#ffdaa5" stroke="#5a316c" stroke-width="2"/>
</svg>"""
MANIFEST = """{"schema_version":"1.0", "source_canvas":{"width":120,"height":160},
"text_elements":[{"id":"drawing-title","content":"Sketch","x":32,"y":143,
"font_size":15,"font_family":"sans-serif","fill":"#493154","paint_order":10}]}"""


class AnimePlaybackTests(unittest.TestCase):
    def test_background_receipt_binds_mode_and_waits_for_verified_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "source.png"
            job = root / "job"
            image.write_bytes(b"recognition input")
            calls = []
            responses = iter(["processing", "completed"])

            def api(action, **kwargs):
                calls.append(action)
                if action == "upload":
                    self.assertEqual(Path(kwargs["image_path"]).read_bytes(), image.read_bytes())
                    return {"image_id": "anime_fixture"}
                if action == "status":
                    return {"status": next(responses), "credits_left": 21}
                self.assertEqual(action, "download")
                Path(kwargs["output_path"]).write_bytes(VECTOR)
                return {"ok": True}

            options = dict(thread_id=THREAD, application=None, image=image, mode="anime",
                           authorize_wake=True, call=api)
            state = receiver.prepare(job, **options)
            self.assertEqual(receiver.prepare(job, **options), state)
            self.assertEqual(state["drawing_mode"], "anime")
            self.assertFalse(receiver.receive(job, state, api))
            self.assertFalse(Path(state["output_svg"]).exists())
            self.assertTrue(receiver.receive(job, state, api))
            self.assertEqual(calls, ["upload", "status", "status", "download"])
            self.assertEqual(receiver.read(job)["svg_sha256"], receiver.digest(state["output_svg"]))
            self.assertFalse(list(job.glob("*.mp4")))

    def test_image_recognition_and_text_restore_precede_display_on_each_platform(self):
        for os_name, vectorizer, svg_opt, input_opt in (
            ("Windows", "vectorize-xiaomiao.ps1", "-OutputSvg", "-InputImage"),
            ("Darwin", "vectorize_xiaomiao.py", "--output-svg", "--input-image"),
        ):
            with self.subTest(platform=os_name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                image = root / "cleaned.png"
                image.write_bytes(b"submitted image")
                manifest = root / "letters.json"
                manifest.write_text(MANIFEST, encoding="utf-8")
                invoked = []
                real_run = subprocess.run

                def run(command, **options):
                    if any(Path(arg).name == vectorizer for arg in command):
                        invoked.append("recognize")
                        # Windows runners can use an 8.3 alias for the same temporary directory.
                        submitted = Path(command[command.index(input_opt) + 1])
                        self.assertTrue(submitted.samefile(image), (submitted, image))
                        self.assertEqual(submitted.read_bytes(), b"submitted image")
                        Path(command[command.index(svg_opt) + 1]).write_bytes(VECTOR)
                        return subprocess.CompletedProcess(command, 0)
                    script = Path(command[1]).name
                    if script == "render_anime_playback.py":
                        self.assertEqual(invoked, ["recognize", "restore"])
                        master = Path(command[command.index("--input-svg") + 1])
                        self.assertIn(">Sketch</", master.read_text(encoding="utf-8"))
                        invoked.append("display")
                        return subprocess.CompletedProcess(command, 0)
                    if script == "merge_live_text.py":
                        invoked.append("restore")
                    return real_run(command, **options)

                args = ["run_from_image.py", "--input-image", str(image), "--mode", "anime",
                        "--output-root", str(root / "output"), "--text-manifest", str(manifest)]
                with (patch.object(sys, "argv", args),
                      patch.object(image_entry.platform, "system", return_value=os_name),
                      patch.object(image_entry.subprocess, "run", side_effect=run)):
                    self.assertEqual(image_entry.main(), 0)
                self.assertEqual(invoked, ["recognize", "restore", "display"])

    def test_replay_reuses_the_same_svg_for_video_and_optional_native_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            master = root / "master.svg"
            master.write_bytes(VECTOR)
            for application, backend in ((None, []), ("ppt", ["run_from_svg.py"]), ("ai", ["run_illustrator.py"])):
                with self.subTest(application=application):
                    args = ["run_cell_su7.py", "--input-svg", str(master), "--mode", "anime",
                            "--output-root", str(root / (application or "video-only"))]
                    if application:
                        args.extend(["--application", application])
                    with (patch.object(sys, "argv", args),
                          patch.object(selector.subprocess, "check_output", return_value="shibielujing1\n"),
                          patch.object(selector.subprocess, "run") as run):
                        self.assertEqual(selector.main(), 0)
                    commands = [call.args[0] for call in run.call_args_list]
                    self.assertEqual([Path(cmd[1]).name for cmd in commands], backend + ["render_anime_playback.py"])
                    self.assertTrue(all(str(master) in cmd and "--mode" not in cmd for cmd in commands))

    def test_unvalidated_input_creates_no_video(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "raster.svg"
            source.write_text('<svg viewBox="0 0 50 50"><image href="opaque.png"/></svg>', encoding="utf-8")
            output = Path(directory) / "invalid.mp4"
            with self.assertRaisesRegex(ValueError, "Master SVG validation failed"):
                anime.render_video(source, output, 5)
            self.assertFalse(output.exists())

    @unittest.skipUnless(
        all(importlib.util.find_spec(name) for name in ("resvg_py", "skimage", "scipy", "PIL"))
        and shutil.which("ffmpeg"), "optional anime rendering dependencies",
    )
    def test_clip_encodes_and_finishes_at_the_full_master(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as directory, patch.object(anime, "LONG_EDGE", 256):
            master = Path(directory) / "master.svg"
            master.write_bytes(VECTOR)
            graphics, finished = anime.render_svg(master, [4, 6, 120, 160])
            self.assertEqual(graphics.shape, (256, 192, 3))
            frames = list(anime.animation_frames(graphics, finished, 40))
            self.assertTrue(np.all(frames[0] == 255))
            for early, later in ((0, 8), (8, 22), (22, 32)):
                self.assertGreater(np.count_nonzero(frames[early] != frames[later]), 100)
            self.assertTrue(np.array_equal(frames[-1], finished))
            video = Path(directory) / "sample.mp4"
            self.assertEqual(anime.render_video(master, video, 5)["duration_seconds"], 5)
            self.assertGreater(video.stat().st_size, 1000)
            with self.assertRaisesRegex(ValueError, "new .mp4"):
                anime.render_video(master, video, 5)


if __name__ == "__main__":
    unittest.main()
