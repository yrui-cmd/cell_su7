"""Opt-in routing and recovery without a credential, network or charge."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if not (SCRIPTS / "gradient_tracing.py").is_file():
    SCRIPTS = ROOT / "plugins/cell_su7/skills/cell_su7/scripts"
sys.path.insert(0, str(SCRIPTS))
import gradient_tracing as hd
import present_recognition as live
import run_from_image as foreground
import receive_and_wake as receiver
import run_cell_su7 as entry
import vectorize_xiaomiao as vectorizer
import xiaomiao

THREAD = "11111111-1111-4111-8111-111111111111"
ID = "hdimg_0123456789abcdef0123"
SVG = b'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">
<defs><linearGradient id="g"><stop stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient></defs>
<path id="p" d="M0 0H20V20Z" fill="url(#g)"/></svg>'''


class TransportTests(unittest.TestCase):
    def test_upload_request_paths_and_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.png"
            Image.new("RGB", (4, 4), "green").save(source)
            response = MagicMock()
            response.__enter__.return_value = response
            response.status = 201
            response.read.return_value = json.dumps({"image_id": ID}).encode()
            with patch.object(hd, "token", return_value="test-only"), \
                    patch("urllib.request.build_opener") as build:
                build.return_value.open.return_value = response
                hd.api("upload", image_path=source, approve_high_cost=True, idempotency_key="example-order")
                request = build.return_value.open.call_args.args[0]
                self.assertEqual(request.full_url, "https://xiaomiao-ai.com/api/hd-images")
                self.assertEqual(request.get_method(), "POST")
                self.assertEqual(request.get_header("Idempotency-key"), "example-order")
                self.assertIsInstance(build.call_args.args[0], xiaomiao.NoRedirect)
                self.assertEqual(build.return_value.open.call_count, 1)
            with patch.object(xiaomiao, "get_token", return_value="test-only"), \
                    patch("urllib.request.build_opener") as ordinary, \
                    patch.object(sys, "argv", ["adapter", "upload", "--image-path", str(source)]), \
                    contextlib.redirect_stdout(io.StringIO()):
                ordinary.return_value.open.return_value = response
                xiaomiao.main()
                self.assertIsInstance(ordinary.call_args.args[0], xiaomiao.NoRedirect)
                request = ordinary.return_value.open.call_args.args[0]
                self.assertEqual(request.full_url, "https://xiaomiao-ai.com/api/images")
                self.assertIsNone(request.get_header("Idempotency-key"))


    def test_standard_rejects_replacement_origin_before_credential_lookup(self):
        with patch.object(sys, "argv", ["adapter", "upload", "--base-url", "http://localhost"]), \
                patch.object(xiaomiao, "get_token") as credential, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                xiaomiao.main()
            credential.assert_not_called()

    def test_standard_requests_the_real_svg_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "result.svg"
            args = ["adapter", "download", "--image-id", "img_example", "--output-path", str(output)]
            with patch.object(sys, "argv", args), patch.object(xiaomiao, "get_token", return_value="test-only"), \
                    patch.object(xiaomiao, "request", return_value=(200, SVG, "image/svg+xml")) as service, \
                    contextlib.redirect_stdout(io.StringIO()):
                xiaomiao.main()
                self.assertEqual(service.call_args.args, ("GET", "https://xiaomiao-ai.com/api/images/img_example/result"))
                self.assertEqual(output.read_bytes(), SVG)


class GradientTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Match the receiver's canonical directory despite symlinks and Windows short names.
        self.input = Path(tmp.name).resolve() / "source.png"
        Image.new("RGB", (20, 20), "green").save(self.input)
        self.root = self.input.parent / "job"
        self.calls = []
        self.balance = {"required_credits": 5, "available_credits": 5, "can_submit": True}
        self.result_hash = hashlib.sha256(SVG).hexdigest()
        self.lose_receipt = False
        self.enterContext(patch.object(hd, "token", return_value="test-only"))
        self.enterContext(patch.object(xiaomiao, "request", side_effect=self.service))
        self.enterContext(patch.object(receiver, "wake", side_effect=AssertionError("unexpected wake")))

    def service(self, method, url, **kwargs):
        path = url.removeprefix("https://xiaomiao-ai.com")
        self.calls.append((method, path))
        if path == "/api/hd-images/balance":
            response = self.balance
        elif path == "/api/hd-images":
            state = receiver.read(self.root)
            self.assertEqual(state["status"], "submitting")
            self.assertEqual(kwargs["idempotency_key"], state["idempotency_key"])
            self.assertIn(self.input.read_bytes(), kwargs["data"])
            self.assertIn(b'name="image"', kwargs["data"])
            if self.lose_receipt:
                raise TimeoutError()
            response = {"image_id": ID, "credits_left": 0, "charged_credits": 5}
        elif path == "/api/hd-images/" + ID:
            response = {"status": "completed", "result": {"sha256": self.result_hash}}
        elif path == "/api/hd-images/" + ID + "/result":
            return 200, SVG, "image/svg+xml"
        else:
            raise AssertionError(path)
        return 200, json.dumps(response).encode(), "application/json"

    def prepare(self, **changes):
        opts = dict(thread_id=THREAD, application="ai", mode="trace", authorize_wake=True,
                    gradient_tracing=True, image=self.input, approve_high_cost=True)
        opts.update(changes)
        return receiver.prepare(self.root, **opts)

    def test_normal_never_uses_hd_even_with_approval(self):
        actions = []
        def normal(action, **kwargs):
            actions.append(action)
            self.assertNotIn("gradient_tracing", kwargs)
            return {"image_id": "img_standard"}
        state = self.prepare(gradient_tracing=False, call=normal)
        self.assertEqual((actions, self.calls, state["estimated_credits"]), (["upload"], [], 1))
        with self.assertRaisesRegex(ValueError, "different recognition service"):
            self.prepare()

    def test_no_approval_or_insufficient_balance_never_uploads(self):
        with self.assertRaisesRegex(ValueError, "CREDIT_CONFIRM"):
            self.prepare(credits=1, approve_high_cost=False)
        self.assertFalse(self.root.exists())
        self.assertFalse(self.calls)
        for invalid in ({"available_credits": 4}, {"required_credits": 6}, {"can_submit": False},
                        {"available_credits": "100"}, {"ok": False}):
            with self.subTest(invalid=invalid), patch.dict(self.balance, invalid):
                with self.assertRaises(ValueError):
                    self.prepare()
        self.assertFalse((self.root / receiver.STATE).exists())
        self.assertTrue(all(method == "GET" for method, path in self.calls))

    def test_approved_job_binds_price_route_mode_and_download(self):
        state = self.prepare(credits=1)
        self.assertEqual(state["estimated_credits"], 5)
        self.assertEqual(state["drawing_mode"], "trace")
        self.assertEqual(state["max_cursor_cm_per_second"], 3.0)
        self.assertTrue(receiver.receive(self.root, state))
        self.assertEqual(state["credits_left"], 0)
        self.assertEqual(Path(state["output_svg"]).read_bytes(), SVG)
        self.assertTrue(receiver.receive(self.root, self.prepare()))
        self.assertEqual(self.calls, [
            ("GET", "/api/hd-images/balance"), ("POST", "/api/hd-images"),
            ("GET", "/api/hd-images/" + ID), ("GET", "/api/hd-images/" + ID + "/result")])

    def test_no_local_substitution_for_either_recognition_type(self):
        for gradient in (False, True):
            with self.subTest(gradient=gradient):
                self.root = self.input.parent / str(gradient)
                self.root.mkdir()
                local = self.root / "received-vector.svg"
                local.write_bytes(SVG)
                calls = []

                def offline(action, **kwargs):
                    calls.append(action)
                    if action == "balance":
                        return self.balance
                    raise ConnectionError("Xiaomiao unavailable")

                with self.assertRaises(ConnectionError):
                    self.prepare(gradient_tracing=gradient, call=offline)
                state = receiver.read(self.root)
                self.assertEqual(state["status"], "submit_unknown")
                self.assertIsNone(state["image_id"])
                self.assertNotIn("svg_sha256", state)
                self.assertEqual(calls, ["balance", "upload"] if gradient else ["upload"])
                with self.assertRaisesRegex(ValueError, "Missing Xiaomiao"):
                    receiver.receive(self.root, state, offline)

    def test_mismatched_job_cannot_be_used_for_drawing(self):
        state = self.prepare(image_id="img_original", image=None, gradient_tracing=False)
        with self.assertRaisesRegex(ValueError, "different job"):
            receiver.receive(self.root, state, lambda *a, **k: {"image_id": "img_other", "status": "completed"})
        self.assertFalse(Path(state["output_svg"]).exists())

    def test_lost_ack_cannot_resubmit(self):
        self.lose_receipt = True
        with self.assertRaises(TimeoutError):
            self.prepare()
        with self.assertRaisesRegex(ValueError, "unknown"):
            self.prepare()
        self.assertEqual(receiver.read(self.root)["status"], "submit_unknown")
        self.assertEqual([method for method, _ in self.calls], ["GET", "POST"])

    def test_existing_id_does_not_upload_or_charge_and_checks_hash(self):
        state = self.prepare(image_id=ID, image=None, approve_high_cost=False, gradient_tracing=False)
        self.result_hash = "0" * 64
        with self.assertRaisesRegex(ValueError, "hash"):
            receiver.receive(self.root, state)
        self.assertFalse(Path(state["output_svg"]).exists())
        self.assertEqual([method for method, _ in self.calls], ["GET", "GET"])

    def test_result_urls_are_restricted_to_original_job_and_host(self):
        public = "/api/hd-images/" + ID + "/result"
        for url in ["https://example.org" + public, public + "?untrusted=1",
                    "/api/hd-images/" + ID + "/file"]:
            self.assertEqual(hd.result_path(ID, download=True, url=url), public)
        self.assertEqual(hd.result_path(ID, download=True, url=hd.ORIGIN + public), public)

    def test_foreground_preserves_result_and_does_not_wake_or_resubmit(self):
        output = self.input.with_suffix(".svg")
        self.root = Path(str(output) + ".recognition")
        args = ["vectorize", "--input-image", str(self.input), "--output-svg", str(output),
                "--gradient-tracing", "--approve-high-cost"]
        for _ in range(2):
            with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(vectorizer.main(), 0)
            self.assertEqual(output.read_bytes(), SVG)
        self.assertEqual(len(self.calls), 4)

    def control(self, action, *opts, thread=THREAD):
        argv = ["receiver", action, "--job-dir", str(self.root), "--thread-id", thread, *opts]
        output = io.StringIO()
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(output):
            receiver.main()
        return json.loads(output.getvalue())

    def ready(self, **kw):
        state = self.prepare(**kw)
        self.assertTrue(receiver.receive(self.root, state))
        return state["nonce"]

    def mock_desktop(self, script, *args):
        def opt(key):
            return args[args.index(key) + 1]

        self.assertEqual(str(opt("--stop-file")), str(self.root / "stop.request"))
        if script == "ppt_swarm_playback.py":
            self.assertNotIn("--windowed", args)
            source, dest = opt("--input-pptx"), opt("--output-pptx")
            self.assertNotEqual(source, dest)
            self.assertFalse(dest.exists())
            dest.write_bytes(source.read_bytes())
            proof = {"mode": opt("--mode"), "source_sha256": receiver.digest(source),
                     "pages": {"256": {"rendered_frames": 12}}}
            dest.with_suffix(".playback.complete.json").write_text(json.dumps(proof), encoding="utf-8")
        elif script == "run_illustrator.py":
            self.assertNotIn("--dry-run", args)
            for suffix in [".ai", ".png"]:
                opt("--input-svg").with_suffix(suffix).write_bytes(b"test desktop output")
        else:
            self.fail(f"Unexpected desktop command {script}")

    def test_ack_starts_real_preparation_then_ppt_once(self):
        from zipfile import ZipFile
        manifest = self.input.parent / "labels.json"
        manifest.write_text(json.dumps({"schema_version": "1.0", "text_elements": [
            dict(id="sample", content="Hello", x=.5, y=.5, coordinate_space="normalized",
                 font_size=.08, font_size_space="normalized", font_family="Arial")
        ]}), encoding="utf-8")
        nonce = self.ready(application="ppt", text_manifest=manifest, max_cursor_cm_per_second=1.25)
        api_count = len(self.calls)
        execute = live.execute
        calls = []

        def render(script, *args):
            calls.append((script, args))
            if script == "ppt_swarm_playback.py":
                return self.mock_desktop(script, *args)
            self.assertIn(script, {"merge_live_text.py", "run_from_svg.py"})
            return execute(script, *args)

        with patch.object(live.platform, "system", return_value="Windows"), patch.object(live, "execute", render):
            result = self.control("ack", "--nonce", nonce)["presentation"]
            self.assertEqual(result, self.control("ack", "--nonce", nonce)["presentation"])
        self.assertEqual([p[0] for p in calls], ["merge_live_text.py", "run_from_svg.py", "ppt_swarm_playback.py"])
        self.assertIn("trace", calls[-1][1])
        self.assertIn("1.25", calls[-1][1])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(self.calls), api_count)
        self.assertEqual((self.root / "received-vector.svg").read_bytes(), SVG)
        with ZipFile(result["pptx"]) as ppt:
            xml = ppt.read("ppt/slides/slide1.xml")
            self.assertIn(b"<a:gradFill", xml)
            self.assertIn(b"<a:custGeom", xml)
            self.assertIn(b"Hello", xml)
            self.assertNotIn(b"<p:pic", xml)

    def test_unavailable_desktop_resumes_from_prepared_ppt_without_recognition(self):
        nonce = self.ready(application="ppt", mode=None)
        before = self.calls.copy()
        execute = live.execute
        def interrupted(script, *args):
            if script == "ppt_swarm_playback.py":
                # An output copy without proof of rendered frames is not a completed presentation.
                args[args.index("--output-pptx")+1].write_bytes(b"staged")
                return
            self.assertEqual(script, "run_from_svg.py")
            execute(script, *args)
        with patch.object(live.platform, "system", return_value="Windows"):
            with patch.object(live, "execute", interrupted), self.assertRaises(FileNotFoundError):
                self.control("ack", "--nonce", nonce)
            prior = json.loads((self.root / "presentation.json").read_text(encoding="utf-8"))
            self.assertEqual(prior["status"], "interrupted")
            with patch.object(live, "execute", side_effect=self.mock_desktop) as desktop:
                result = self.control("resume")
                self.assertIn("drag", desktop.call_args.args)
                self.assertNotIn("--max-cursor-cm-per-second", desktop.call_args.args)
                self.assertNotEqual(prior["preview"], result["preview"])
                self.assertEqual(result["status"], "completed")
                self.assertEqual(desktop.call_count, 1)
        self.assertEqual(self.calls, before)

    def test_stopped_wrong_chat_wrong_nonce_or_modified_source_never_draws(self):
        nonce = self.ready()
        with patch.object(live, "execute") as draw:
            with self.assertRaises(ValueError):
                self.control("ack", "--nonce", nonce, thread="another")
            with self.assertRaises(ValueError):
                self.control("ack", "--nonce", "invalid")
            self.control("stop")
            with self.assertRaisesRegex(ValueError, "Stopped"):
                self.control("ack", "--nonce", nonce)
            (self.root / "stop.request").unlink()
            (self.root / "received-vector.svg").write_bytes(SVG + b" ")
            with self.assertRaisesRegex(ValueError, "hash"):
                self.control("ack", "--nonce", nonce)
            self.assertFalse((self.root / "wake-received.json").exists())
            draw.assert_not_called()

    def test_explicit_file_only_survives_duplicate_ack(self):
        nonce = self.ready()
        with patch.object(live, "execute") as draw:
            self.assertTrue(self.control("ack", "--nonce", nonce, "--file-only")["acknowledged"])
            self.assertNotIn("presentation", self.control("ack", "--nonce", nonce))
            draw.assert_not_called()

    def test_original_illustrator_mode_and_speed_run_once(self):
        nonce = self.ready()
        with patch.object(live, "execute", side_effect=self.mock_desktop) as draw:
            result = self.control("ack", "--nonce", nonce)["presentation"]
            self.assertEqual(result["status"], "completed")
            self.assertEqual(draw.call_args.args[0], "run_illustrator.py")
            self.assertIn("trace", draw.call_args.args)
            self.assertIn("3.0", draw.call_args.args)
            self.control("ack", "--nonce", nonce)
            self.assertEqual(draw.call_count, 1)

    def test_video_only_renders_and_displays_the_verified_master(self):
        nonce = self.ready(application=None, mode="anime")
        def render(script, *args):
            self.assertEqual(script, "render_anime_playback.py")
            self.assertEqual(args[args.index("--input-svg")+1].read_bytes(), SVG)
            args[args.index("--output-video")+1].write_bytes(b"test video")
        with patch.object(live, "execute", render), patch.object(live, "show_video") as player:
            result = self.control("ack", "--nonce", nonce)["presentation"]
            player.assert_called_once_with(Path(result["mp4"]), self.root / "stop.request")
            self.assertNotIn("pptx", result)

    def test_foreground_binds_mode_and_launches_after_receipt(self):
        self.root = self.input.parent / "out" / "shibielujing1"
        argv = ["image", "--application", "ppt", "--input-image", str(self.input),
                "--output-root", str(self.root.parent), "--gradient-tracing", "--approve-high-cost",
                "--mode", "trace", "--max-cursor-cm-per-second", "2"]
        def verify(root, **kwargs):
            state = receiver.read(root)
            self.assertEqual(state["drawing_mode"], "trace")
            self.assertEqual(state["application"], "ppt")
            self.assertEqual(state["max_cursor_cm_per_second"], 2)
            self.assertEqual(state["svg_sha256"], self.result_hash)
            self.assertEqual(state["wake_state"], "disabled")
            return {"ok": True}
        with patch.object(sys, "argv", argv), patch.object(live, "present", side_effect=verify) as launch, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(foreground.main(), 0)
            self.assertEqual(launch.call_count, 1)
            self.assertEqual(sum(m == "POST" for m, _ in self.calls), 1)

    def test_top_level_routing_and_hidden_help(self):
        standard = ["run", "--application", "ppt", "--input-image", str(self.input),
                    "--output-root", str(self.root)]
        with patch.object(sys, "argv", ["run", "--help"]), contextlib.redirect_stdout(io.StringIO()) as help_text:
            with self.assertRaises(SystemExit):
                entry.main()
            self.assertNotIn("gradient", help_text.getvalue().lower())
        with patch.object(sys, "argv", standard + ["--gradient-tracing"]), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                entry.main()
            self.assertFalse(self.root.exists())
        for system, extra, flag in [
            ("Windows", [], "-GradientTracing"), ("Darwin", [], "--gradient-tracing"),
            ("Windows", ["--mode", "anime"], "--gradient-tracing"),
            ("Windows", ["--background", "--thread-id", THREAD, "--authorize-wake"], "--gradient-tracing")]:
            args = standard + ["--gradient-tracing", "--approve-high-cost"] + extra
            with self.subTest(system=system, extra=extra), patch.object(entry.platform, "system", return_value=system), \
                    patch.object(sys, "argv", args), patch.object(entry.subprocess, "run") as run, \
                    patch.object(entry.subprocess, "check_output", return_value="shibielujing1"):
                entry.main()
                command = run.call_args.args[0]
                self.assertIn(flag, command)
                self.assertIn("5", command)
                self.assertIn("-ApproveHighCost" if flag.startswith("-G") else "--approve-high-cost", command)


class NativePaintTests(unittest.TestCase):
    def atoms(self, data):
        from xml.etree import ElementTree as ET
        import prepare_geometry_cache as ppt
        import prepare_illustrator_cache as ai
        paints = []
        for builder in (ppt, ai):
            root = ET.fromstring(data)
            builder.validate_tree(root)
            paints.append([a["paintParts"] for a in builder.collect_atoms(root)])
        self.assertEqual(*paints)
        return paints[0]

    def test_gradient_stops_radial_direction_and_native_opacity(self):
        from run_cell_ppt_ooxml import paint_xml
        svg = """<svg viewBox="0 0 100 100"><defs>
        <linearGradient id="a"><stop stop-color="#f00"/>
        <stop offset="1" style="stop-color:#00f;stop-opacity:40%"/></linearGradient>
        <radialGradient id="b" href="#a"/></defs>
        <circle cx="50" cy="50" r="50" fill="url(#b)" fill-opacity=".5"/>
        <rect width="100" height="100" style="fill:none;stroke:url('#a')"/></svg>"""
        circle, rect = self.atoms(svg)
        radial = paint_xml(circle[0], "fill", (1, 0, 0, 0, 0), (0, 0, 100, 100))
        self.assertIn('<a:path path="circle">', radial)
        self.assertIn('<a:gs pos="0"><a:srgbClr val="FF0000"><a:alpha val="50000"/>', radial)
        self.assertIn('<a:gs pos="70711"><a:srgbClr val="0000FF"><a:alpha val="20000"/>', radial)
        self.assertEqual(rect[0]["strokeGradient"]["axis"], [100, 0])
        linear = paint_xml(rect[0], "stroke", (1, 0, 0, 0, 0), (0, 0, 100, 100))
        self.assertIn('<a:lin ang="0" scaled="0"/>', linear)

    def test_user_space_transform_and_inherited_paint(self):
        from run_cell_ppt_ooxml import paint_xml
        svg = """<svg viewBox="0 0 100 100"><defs>
        <linearGradient id="a" gradientUnits="userSpaceOnUse" x1="25" x2="75"
         gradientTransform="rotate(90 50 50)"><stop stop-color="black"/>
        <stop offset="100%" stop-color="white"/></linearGradient></defs>
        <g transform="translate(10 20)" fill="url(#a)"><rect width="100" height="100"/></g></svg>"""
        paint = self.atoms(svg)[0][0]
        xml = paint_xml(paint, "fill", (1, 0, 0, 0, 0), (10, 20, 100, 100))
        self.assertIn('<a:lin ang="5400000"', xml)
        self.assertIn('<a:gs pos="25000">', xml)
        self.assertIn('<a:gs pos="75000">', xml)

    def test_unsafe_or_unknown_references_are_not_replaced_with_a_solid_color(self):
        for data in [SVG.replace(b"url(#g)", b"url(#missing)"),
                     SVG.replace(b"url(#g)", b"url(https://example.org/g)"),
                     SVG.replace(b'id="g"', b'id="g" href="#g"'),
                     SVG.replace(b'id="g"', b'id="g" href="file:///local"'),
                     SVG.replace(b'fill="url(#g)"', b'style="fill:url(#g);filter:url(#g)"')]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.atoms(data)


if __name__ == "__main__":
    unittest.main()
