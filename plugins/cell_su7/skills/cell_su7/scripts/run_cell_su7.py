#!/usr/bin/env python3
"""Cross-platform selector for prepared images or approved SVGs."""
import argparse
from pathlib import Path
import platform
import subprocess
import sys
from path_speed import playback_speed, trace_speed

def main():
    parser=argparse.ArgumentParser()
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--input-image',type=Path)
    source.add_argument('--input-svg',type=Path)
    parser.add_argument('--text-manifest',type=Path)
    parser.add_argument('--output-root',required=True,type=Path)
    parser.add_argument('--application',choices=['ppt','ai'], help='Editable output backend')
    parser.add_argument('--estimated-credits',type=int,default=1)
    parser.add_argument('--approve-high-cost',action='store_true')
    parser.add_argument('--gradient-tracing',action='store_true',help=argparse.SUPPRESS)
    parser.add_argument('--background',action='store_true',help='Python receives the SVG then wakes the original chat; no scheduler')
    parser.add_argument('--thread-id')
    parser.add_argument('--authorize-wake',action='store_true')
    parser.add_argument('--mode', choices=['quick','trace','anime'],
                        help='Selected native playback mode or anime drawing video')
    parser.add_argument('--max-cursor-cm-per-second', type=trace_speed)
    args=parser.parse_args()
    if args.gradient_tracing:
        if not args.input_image:
            parser.error('Gradient recognition requires a raster input')
        if not args.approve_high_cost:
            parser.error('CREDIT_CONFIRM_REQUIRED|estimated=5')
        args.estimated_credits = 5
    if args.application is None and args.mode != 'anime':
        parser.error('--application is required for native drawing')
    try:
        speed = playback_speed(args.application, args.mode, args.max_cursor_cm_per_second,
                               gradient_tracing=args.gradient_tracing)
    except ValueError as error:
        parser.error(str(error))
    scripts=Path(__file__).resolve().parent
    if args.background:
        if not args.input_image or not args.thread_id or not args.authorize_wake:
            parser.error('--background requires --input-image, --thread-id and --authorize-wake')
        if args.estimated_credits>1 and not args.approve_high_cost:
            parser.error('CREDIT_CONFIRM_REQUIRED')
        name=subprocess.check_output([sys.executable,str(scripts/'allocate_shibielujing_name.py'),
                                      '--root',str(args.output_root)],text=True).strip()
        command=[sys.executable,str(scripts/'receive_and_wake.py'),'start','--job-dir',str(args.output_root/name),
                 '--input-image',str(args.input_image),'--thread-id',args.thread_id,
                 '--authorize-wake','--estimated-credits',str(args.estimated_credits)]
        if args.application: command+=['--application',args.application]
        if args.text_manifest: command+=['--text-manifest',str(args.text_manifest)]
        if args.approve_high_cost: command+=['--approve-high-cost']
    elif args.input_svg:
        if args.text_manifest:
            parser.error('Merge the text manifest into the approved SVG before using --input-svg')
        name=subprocess.check_output([sys.executable,str(scripts/'allocate_shibielujing_name.py'),'--root',str(args.output_root)],text=True).strip()
        if args.application:
            command=[sys.executable,str(scripts/('run_from_svg.py' if args.application=='ppt' else 'run_illustrator.py')),
                     '--input-svg',str(args.input_svg),'--output-root',str(args.output_root),'--job-name',name]
        if args.mode == 'anime':
            job = args.output_root / name
            job.mkdir(parents=True)
            if args.application:
                subprocess.run(command, check=True)
            subprocess.run([
                sys.executable, str(scripts/'render_anime_playback.py'),
                '--input-svg', str(args.input_svg), '--output-video',
                str(job / f'{name}-anime.mp4'),
            ], check=True)
            return 0
    elif platform.system()=='Windows' and args.mode != 'anime':
        command=['powershell','-NoProfile','-ExecutionPolicy','Bypass','-File',str(scripts/'run_cell_su7.ps1'),
                 '-InputImage',str(args.input_image),'-OutputRoot',str(args.output_root),'-Application',args.application,'-EstimatedCredits',str(args.estimated_credits)]
        if args.text_manifest: command+=['-TextManifest',str(args.text_manifest)]
        if args.approve_high_cost: command+=['-ApproveHighCost']
    else:
        command=[sys.executable,str(scripts/'run_from_image.py'),'--input-image',str(args.input_image),
                 '--output-root',str(args.output_root),'--estimated-credits',str(args.estimated_credits)]
        if args.application: command+=['--application',args.application]
        if args.text_manifest: command+=['--text-manifest',str(args.text_manifest)]
        if args.approve_high_cost: command+=['--approve-high-cost']
    if args.gradient_tracing:
        command.append('-GradientTracing' if command[0] == 'powershell' else '--gradient-tracing')
    if args.mode is not None:
        if args.input_image and platform.system() == 'Windows' and not args.background and args.mode != 'anime':
            command.extend(['-Mode', args.mode.capitalize()])
            if speed is not None:
                command.extend(['-MaxCursorCmPerSecond', str(speed)])
        else:
            command.extend(['--mode', args.mode])
            if speed is not None:
                command.extend(['--max-cursor-cm-per-second', str(speed)])
    subprocess.run(command,check=True)
    return 0

if __name__=='__main__': raise SystemExit(main())
