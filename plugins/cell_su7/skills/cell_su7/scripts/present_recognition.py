"""Present one verified result on the user's desktop. No image submission or polling."""

import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

from gradient_tracing import JOB_ID
from path_speed import playback_speed
from receive_and_wake import digest, lock, read
from validate_vector_svg import audit_svg

SCRIPTS = Path(__file__).resolve().parent


def execute(script, *args):
    # Keep stdout machine-readable for the receiver; stream drawing progress separately.
    subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], check=True, stdout=sys.stderr)


def check_running(root):
    if (root / "stop.request").exists() or (root / "file-only.request").exists():
        raise RuntimeError("Presentation stopped. Keep the original receipt.")


def verified_source(root, state, thread_id):
    check_running(root)
    if (not state.get("gradient_tracing") or not JOB_ID.fullmatch(state.get("image_id") or "")
            or state.get("remote_status") != "completed" or state.get("status") == "stopped"):
        raise ValueError("A completed gradient recognition receipt is required")
    if state.get("wake_state") == "disabled":
        if state.get("thread_id") is not None or state.get("wake_authorized"):
            raise ValueError("Invalid foreground receipt")
    else:
        ack = json.loads((root / "wake-received.json").read_text(encoding="utf-8"))
        if (not thread_id or not state.get("wake_authorized") or thread_id != state.get("thread_id")
                or ack != {"nonce": state["nonce"], "thread_id": thread_id}):
            raise ValueError("Return to the original chat to acknowledge this receipt")
    source = Path(state["output_svg"])
    if (source.resolve() != root / "received-vector.svg" or digest(source) != state.get("svg_sha256")
            or audit_svg(source, strict_ids=False, allow_raster=False)["status"] != "PASS"):
        raise ValueError("The original received SVG failed validation")
    return source


def require_output(path):
    if not path.is_file() or not path.stat().st_size:
        raise RuntimeError(f"Missing presentation output: {path}")
    return str(path)


def show_video(path, stop):
    player = shutil.which("ffplay")
    if not player:
        raise RuntimeError(f"Open the finished MP4 for playback; ffplay unavailable: {path}")
    with subprocess.Popen([player, "-loglevel", "error", "-autoexit", "-fs", str(path)]) as proc:
        while proc.poll() is None:
            if stop.exists():
                proc.terminate()
                raise RuntimeError("Playback stopped")
            try:
                proc.wait(timeout=.25)
            except subprocess.TimeoutExpired:
                pass
        if proc.returncode:
            raise RuntimeError(f"Could not play {path}")


def present(root, *, thread_id=None):
    root = Path(root).resolve()
    with lock(root, "presentation.lock"):
        state = read(root)
        raw = verified_source(root, state, thread_id)
        app, mode = state.get("application"), state.get("drawing_mode") or "quick"
        if app not in ("ppt", "ai") and not (app is None and mode == "anime"):
            raise ValueError("The original application choice is missing")
        speed = playback_speed(app, mode, state.get("max_cursor_cm_per_second"), gradient_tracing=True)
        pace = ["--max-cursor-cm-per-second", str(speed)] if speed is not None else []
        stop = root / "stop.request"
        name = root.name if re.fullmatch(r"shibielujing[0-9]+", root.name) else "shibielujing1"
        job = root if name == root.name else root / name
        job.mkdir(exist_ok=True)
        marker = root / "presentation.json"
        identity = dict(image_id=state["image_id"], svg_sha256=state["svg_sha256"],
                        application=app, mode=mode, max_cursor_cm_per_second=speed)
        result = dict(identity, base_name=name)
        if marker.exists():
            result = json.loads(marker.read_text(encoding="utf-8"))
            if any(result.get(k) != v for k, v in identity.items()):
                raise ValueError("Presentation belongs to a different job or mode")
            if result["status"] == "completed":
                return result
        elif state.get("input_pptx"):
            result.update(input_pptx=state["input_pptx"], slide_index=state["slide_index"])

        def checkpoint(status):
            result["status"] = status
            temp = marker.with_suffix(".tmp")
            temp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(marker)

        master = job / f"{name}.svg"
        checkpoint("preparing")
        try:
            if master.exists():
                if digest(master) != result.get("master_sha256"):
                    raise ValueError("Preserving an existing or edited Master SVG. Review it before playback.")
            else:
                pending = job / f"{name}.part.svg"
                if state.get("text_manifest"):
                    execute("merge_live_text.py", "--input-svg", raw, "--text-manifest",
                            state["text_manifest"], "--output-svg", pending)
                else:
                    shutil.copyfile(raw, pending)
                if audit_svg(pending, strict_ids=False, allow_raster=False)["status"] != "PASS":
                    raise ValueError("Master SVG failed validation")
                pending.replace(master)
                result.update(master_svg=str(master), master_sha256=digest(master))
            checkpoint("prepared")
            check_running(root)
            common = ["--input-svg", master, "--output-root", job.parent, "--job-name", name]
            if app == "ppt":
                deck = job / f"{name}.pptx"
                if "pptx" not in result:
                    if deck.exists():
                        raise FileExistsError(f"Preserving existing deck: {deck}")
                    extra = []
                    if "input_pptx" in result:
                        if digest(result["input_pptx"]) != state.get("input_pptx_sha256"):
                            raise ValueError("Original deck changed. Keep the existing job.")
                        extra = ["--input-pptx", result["input_pptx"], "--slide-index", result["slide_index"]]
                    execute("run_from_svg.py", *common, *extra)
                    result.update(pptx=require_output(deck), deck_sha256=digest(deck))
                    checkpoint("prepared")
                if digest(deck) != result["deck_sha256"]:
                    raise ValueError("Prepared PowerPoint file changed. Keep the existing deck.")
                if mode != "anime":
                    if platform.system() != "Windows":
                        raise RuntimeError("Editable PPTX saved. Live PowerPoint playback needs a Windows desktop.")
                    # Never hide, reorder or animate pre-existing slides or the delivery deck.
                    preview = Path(tempfile.mkdtemp(prefix="playback-", dir=job))
                    source = deck
                    if "input_pptx" in result:
                        execute("run_from_svg.py", "--input-svg", master, "--output-root", preview, "--job-name", name)
                        source = preview / name / deck.name
                    target = preview / f"{name}-{preview.name}.pptx"
                    result["preview"] = str(target)
                    checkpoint("presenting")
                    check_running(root)
                    execute("ppt_swarm_playback.py", "--input-pptx", source, "--output-pptx", target,
                            "--mode", "drag" if mode == "quick" else "trace", "--stop-file", stop, *pace)
                    require_output(target)
                    proof = json.loads(target.with_suffix(".playback.complete.json").read_text(encoding="utf-8"))
                    if (proof.get("mode") != ("drag" if mode == "quick" else "trace")
                            or proof.get("source_sha256") != digest(source) or not proof.get("pages")
                            or any(page.get("rendered_frames", 0) < 1 for page in proof["pages"].values())):
                        raise RuntimeError("No verified PowerPoint drawing frames")
            elif app == "ai" and "ai" not in result:
                if (not (job / ".illustrator-cache" / "playback.json").exists()
                        and any((job / (name + ext)).exists() for ext in (".ai", ".png"))):
                    raise FileExistsError("Preserving existing Illustrator output")
                checkpoint("presenting")
                execute("run_illustrator.py", *common, "--mode", "trace" if mode == "trace" else "quick",
                        "--stop-file", stop, *pace)
                result.update(ai=require_output(job / f"{name}.ai"), png=require_output(job / f"{name}.png"))
                checkpoint("drawn")
            if mode == "anime":
                check_running(root)
                video = job / f"{name}-anime.mp4"
                if "mp4" not in result:
                    execute("render_anime_playback.py", "--input-svg", master, "--output-video", video)
                    result["mp4"] = require_output(video)
                checkpoint("presenting")
                check_running(root)
                show_video(video, stop)
            check_running(root)
            if digest(raw) != state["svg_sha256"] or digest(master) != result["master_sha256"]:
                raise ValueError("Drawing source changed during playback")
            result["ok"] = True
            checkpoint("completed")
            return result
        except (Exception, KeyboardInterrupt):
            checkpoint("stopped" if stop.exists() else "interrupted")
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-dir", type=Path, required=True)
    parser.add_argument("--thread-id", default=os.environ.get("CODEX_THREAD_ID"))
    args = parser.parse_args()
    print(json.dumps(present(args.job_dir, thread_id=args.thread_id), ensure_ascii=False))
