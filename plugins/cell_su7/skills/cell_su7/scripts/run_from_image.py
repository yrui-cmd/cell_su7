#!/usr/bin/env python3
"""Image-to-editable-PPTX wrapper with optional live text restoration."""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from path_speed import playback_speed, trace_speed


def run(*args: str):
    subprocess.run([sys.executable, *args], check=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--application", choices=["ppt", "ai"])
    parser.add_argument("--input-image", required=True, type=Path)
    parser.add_argument("--text-manifest", type=Path, help="Recorded original text; input image must already be text-free")
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--input-pptx", type=Path)
    parser.add_argument("--slide-index", type=int, default=0)
    parser.add_argument("--estimated-credits", type=int, default=1)
    parser.add_argument("--approve-high-cost", action="store_true")
    parser.add_argument("--gradient-tracing", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument('--mode', choices=['quick','trace','anime'])
    parser.add_argument('--max-cursor-cm-per-second', type=trace_speed)
    args = parser.parse_args()
    if args.gradient_tracing:
        if not args.approve_high_cost:
            parser.error("CREDIT_CONFIRM_REQUIRED|estimated=5")
        args.estimated_credits = 5
    application = args.application or ("ppt" if args.mode != "anime" else None)
    if args.input_pptx and application != "ppt":
        parser.error("--input-pptx requires the PowerPoint backend")
    try:
        speed = playback_speed(application, args.mode, args.max_cursor_cm_per_second,
                               gradient_tracing=args.gradient_tracing)
    except ValueError as error:
        parser.error(str(error))
    scripts = Path(__file__).resolve().parent
    allocator = scripts / "allocate_shibielujing_name.py"
    base_name = subprocess.check_output(
        [sys.executable, str(allocator), "--root", str(args.output_root.resolve())], text=True
    ).strip().splitlines()[-1]
    job = args.output_root.resolve() / base_name
    job.mkdir(parents=True, exist_ok=args.mode != "anime" and not args.gradient_tracing)
    if args.gradient_tracing:
        from receive_and_wake import prepare, worker
        from present_recognition import present
        # Bind the intended host and mode before upload, even on a foreground timeout.
        prepare(job, thread_id=None, application=application, image=args.input_image,
                text_manifest=args.text_manifest, gradient_tracing=True, foreground=True,
                approve_high_cost=args.approve_high_cost, mode=args.mode,
                max_cursor_cm_per_second=speed, input_pptx=args.input_pptx, slide_index=args.slide_index)
        state = worker(job, resume_foreground=True)
        if state["status"] != "ready":
            raise SystemExit(f"Recognition {state['status']}. Keep the original job in {job}")
        from vectorize_xiaomiao import balance_message
        print(balance_message(state.get("credits_left")), file=sys.stderr)
        result = present(job)
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        return 0

    if args.text_manifest:
        recorded_manifest = job / "text-manifest.json"
        shutil.copyfile(args.text_manifest.resolve(), recorded_manifest)
        args.text_manifest = recorded_manifest

    raw_svg = job / f"{base_name}-vector.svg"
    master_svg = job / f"{base_name}.svg"
    if args.mode == "anime" and platform.system() == "Windows":
        vector_command = [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
            str(scripts / "vectorize-xiaomiao.ps1"),
            "-InputImage", str(args.input_image.resolve()), "-OutputSvg", str(raw_svg),
            "-EstimatedCredits", str(args.estimated_credits),
        ]
        if args.approve_high_cost:
            vector_command.append("-ApproveHighCost")
        subprocess.run(vector_command, check=True)
    else:
        vector_command = [
            str(scripts / "vectorize_xiaomiao.py"),
            "--input-image", str(args.input_image.resolve()), "--output-svg", str(raw_svg),
            "--estimated-credits", str(args.estimated_credits),
        ]
        if args.approve_high_cost:
            vector_command.append("--approve-high-cost")
        run(*vector_command)
    if args.text_manifest:
        run(str(scripts / "merge_live_text.py"), "--input-svg", str(raw_svg),
            "--text-manifest", str(args.text_manifest.resolve()), "--output-svg", str(master_svg))
    else:
        shutil.copyfile(raw_svg, master_svg)
    if application:
        command = [str(scripts / ("run_from_svg.py" if application == "ppt" else "run_illustrator.py")),
                   "--input-svg", str(master_svg), "--output-root", str(args.output_root.resolve()), "--job-name", base_name]
        if application == "ppt":
            command.extend(["--slide-index", str(args.slide_index)])
            if args.input_pptx:
                command.extend(["--input-pptx", str(args.input_pptx.resolve())])
        if args.mode in ("quick", "trace"):
            command.extend(["--mode", args.mode])
            if speed is not None:
                command.extend(["--max-cursor-cm-per-second", str(speed)])
        run(*command)
    result = {"ok": True, "base_name": base_name, "master_svg": str(master_svg)}
    if args.mode == "anime":
        video = job / f"{base_name}-anime.mp4"
        run(str(scripts / "render_anime_playback.py"), "--input-svg", str(master_svg),
            "--output-video", str(video))
        result["mp4"] = str(video)
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
