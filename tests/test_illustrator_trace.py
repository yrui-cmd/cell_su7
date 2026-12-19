"""Verify Illustrator contour preparation and the public tracing routes without an API call."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if not (SCRIPTS / "run_illustrator.py").exists():
    SCRIPTS = ROOT / "plugins/cell_su7/skills/cell_su7/scripts"
sys.path.insert(0, str(SCRIPTS))

import prepare_illustrator_cache as builder
from prepare_illustrator_trace import traced_outlines
import receive_and_wake
import run_cell_su7
import run_illustrator


SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 100">
  <path d="M10 20 C20 0 50 0 60 20 L60 40 Z M25 22 L40 26 L25 31 Z" fill="#287fc4"/>
  <text x="10" y="80">Editable</text>
</svg>"""


class IllustratorTracingTests(unittest.TestCase):
    def test_curves_and_disconnected_contours_keep_native_starts(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = folder / "source.svg"
            source.write_text(SVG, encoding="utf-8")
            cache, _ = builder.prepare(source, folder / "cache", "trace", 20, 50, 320, 2200)
            main, inner = traced_outlines(cache["atoms"][0])
            self.assertEqual(main["points"][0], (10, 20))
            self.assertEqual(main["points"][-1], (10, 20))
            self.assertEqual(inner["points"][0], (25, 22))
            self.assertEqual(inner["distances"][0], 0)
            self.assertGreater(len(main["points"]), 6)
            self.assertEqual(traced_outlines(cache["atoms"][1]), [])

    def test_selector_routes_trace_and_rate_to_illustrator(self):
        args = ["runner", "--input-svg", "approved.svg", "--output-root", "out",
                "--application", "ai", "--mode", "trace", "--max-cursor-cm-per-second", "2"]
        with (patch.object(sys, "argv", args),
              patch.object(run_cell_su7.subprocess, "check_output", return_value="shibielujing1\n"),
              patch.object(run_cell_su7.subprocess, "run") as run):
            self.assertEqual(run_cell_su7.main(), 0)
        command, = run.call_args.args
        self.assertIn("run_illustrator.py", command[1])
        self.assertEqual(command[-4:], ["--mode", "trace", "--max-cursor-cm-per-second", "2.0"])

    def test_existing_image_receipt_retains_the_selected_speed(self):
        with tempfile.TemporaryDirectory() as temp:
            job = Path(temp)
            options = dict(thread_id="00000000-0000-0000-0000-000000000012", image_id="existing-image",
                           application="ai", authorize_wake=True)
            def no_submit(*args, **kwargs):
                self.fail("An existing recognition must not be submitted again")
            state = receive_and_wake.prepare(job, mode="trace", max_cursor_cm_per_second=2,
                                             call=no_submit, **options)
            self.assertEqual(state["drawing_mode"], "trace")
            self.assertEqual(state["max_cursor_cm_per_second"], 2)
            self.assertEqual(receive_and_wake.prepare(job, call=no_submit, **options), state)

    def test_mac_entry_uses_shared_trace_runtime_and_native_exports(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = folder / "source.svg"
            source.write_text(SVG, encoding="utf-8")
            operations = []

            def illustrator(script, work, **options):
                if script.startswith("(function"):
                    return "Fixture.ai|Layer%201"
                config = json.loads(script.split("=", 1)[1].split(";\n", 1)[0])
                operation = config["operation"]
                operations.append(operation)
                if operation == "trace":
                    self.assertEqual(config["maxCursorCmPerSecond"], 2.0)
                    self.assertTrue(config["traceRuntimePath"].endswith("cell_lct_trace.jsx"))
                    self.assertTrue(config["cursorRuntimePath"].endswith("cell_lct_cursors.jsx"))
                    geometry = json.loads(Path(config["traceGeometryPath"]).read_text(encoding="utf-8"))
                    self.assertEqual(len(geometry["contours"][0]), 2)
                    self.assertEqual(geometry["contours"][1], [])
                    self.assertEqual(options["timeout_seconds"], 86400)
                    return "OK|mode=trace|created=2"
                if operation == "save":
                    Path(config["outputAi"]).write_bytes(b"fixture")
                    return "OK|documentName=Fixture.ai"
                if operation == "export":
                    Path(config["outputPng"]).write_bytes(b"fixture")
                return "OK|mocked"

            args = ["runner", "--input-svg", str(source), "--output-root", temp, "--mode", "trace",
                    "--max-cursor-cm-per-second", "2"]
            with (patch.object(sys, "argv", args),
                  patch.object(run_illustrator.platform, "system", return_value="Darwin"),
                  patch.object(run_illustrator, "mac_display_size",
                               return_value={"widthMm": 600, "heightMm": 340, "basis": "test"}),
                  patch.object(run_illustrator, "invoke_mac", illustrator)):
                self.assertEqual(run_illustrator.main(), 0)
            self.assertEqual(operations, ["trace", "normalize", "save", "export"])
            cache = folder / "shibielujing1/.illustrator-cache/playback.json"
            self.assertFalse(json.loads(cache.read_text(encoding="utf-8"))["trace_in_progress"])


if __name__ == "__main__":
    unittest.main()
