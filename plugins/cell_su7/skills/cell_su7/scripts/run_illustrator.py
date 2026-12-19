#!/usr/bin/env python3
"""Illustrator native batch drawing: Windows COM or macOS AppleScript/JSX."""
import argparse
import json
import platform
import subprocess
import sys
import time
import uuid
from urllib.parse import unquote
from pathlib import Path
import prepare_illustrator_cache as builder
from path_speed import illustrator_options, trace_speed
from prepare_illustrator_trace import mac_display_size, write_trace

BUNDLE = 'com.adobe.illustrator'

def apple_string(value):
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"').replace('\r', '\\r').replace('\n', '\\n') + '"'

def invoke_mac(script, work, *, timeout_seconds=600):
    # Compile against the installed Illustrator dictionary. Existing app only.
    path = work / 'current-call.jsx'
    path.write_text(script, encoding='utf-8')
    apple = ('if not (application id "' + BUNDLE + '" is running) then error "AI_DOCUMENT_REQUIRED: Open Illustrator first"\n'
             'tell application id "' + BUNDLE + '"\n'
             f'with timeout of {timeout_seconds} seconds\n'
             'do javascript (POSIX file ' + apple_string(path) + ' as alias)\n'
             'end timeout\nend tell')
    proc = subprocess.run(['osascript', '-e', apple], capture_output=True, text=True, timeout=timeout_seconds+30)
    if proc.returncode:
        raise RuntimeError('Illustrator AppleScript failed (check macOS Automation permission): ' + proc.stderr.strip())
    result = proc.stdout.strip()
    if result.startswith(('ERROR', 'PARTIAL')):
        raise RuntimeError(result)
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input-svg', required=True, type=Path)
    parser.add_argument('--output-root', required=True, type=Path)
    parser.add_argument('--job-name', default='shibielujing1')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--stop-file', type=Path, help='Live session cancellation flag')
    parser.add_argument('--mode', choices=['quick','trace'], help='Illustrator drawing mode')
    parser.add_argument('--max-cursor-cm-per-second', type=trace_speed)
    args = parser.parse_args()
    try:
        speed = illustrator_options('ai', args.mode, args.max_cursor_cm_per_second)
    except ValueError as error:
        parser.error(str(error))
    if Path(args.job_name).name != args.job_name or args.job_name in {'.','..'}:
        parser.error('job-name must be a single directory name')
    scripts = Path(__file__).resolve().parent
    job = args.output_root.resolve() / args.job_name
    job.mkdir(parents=True, exist_ok=True)
    work = job / '.illustrator-cache'
    if args.stop_file and args.stop_file.exists():
        raise RuntimeError('Presentation stopped')
    if platform.system() == 'Windows' and not args.dry_run:
        command = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                   str(scripts / 'run_cell_lct.ps1'), '-InputSvg', str(args.input_svg.resolve()),
                   '-WorkDir', str(work), '-OutputAi', str(job / (args.job_name + '.ai')),
                   '-OutputPng', str(job / (args.job_name + '.png'))]
        if args.stop_file:
            command.extend(['-StopFile', str(args.stop_file.resolve())])
        if speed is not None:
            command.extend(['-Mode', 'Trace', '-MaxCursorCmPerSecond', str(speed)])
        subprocess.run(command, check=True)
        return 0
    cache, state = builder.prepare(args.input_svg, work, args.job_name, 20, 50, 320, 2200)
    if args.dry_run:
        print(json.dumps({'ok':True,'mode':'dry-run','atoms':len(cache['atoms']),'batches':len(cache['batches']), 'desktop_tested':False}))
        return 0
    if platform.system() != 'Darwin':
        raise RuntimeError('Illustrator host requires Windows or macOS')
    if args.stop_file:
        subprocess.run(['osascript', '-e', 'if not (application id "' + BUNDLE + '" is running) then error "AI_DOCUMENT_REQUIRED"',
                        '-e', 'tell application id "' + BUNDLE + '" to activate'], check=True)
    state_path = work / 'playback.json'
    if state.get('trace_in_progress') and speed is None:
        raise RuntimeError('Resume the incomplete Illustrator tracing job with --mode trace')
    fields = invoke_mac('(function(){if(!app.documents.length)return "ERROR|AI_DOCUMENT_REQUIRED";var d=app.activeDocument;return encodeURIComponent(d.name)+"|"+encodeURIComponent(d.activeLayer.name);}())', work).split('|')
    if len(fields) != 2:
        raise RuntimeError('Invalid Illustrator document response')
    info = dict(name=unquote(fields[0]),layer=unquote(fields[1]))
    if state.get('target_document') and (state['target_document'] != info['name'] or state.get('target_layer') != info['layer']):
        raise RuntimeError('Resume requires the same active Illustrator document and layer')
    state.update(target_document=info['name'], target_layer=info['layer'])
    builder.write_json_atomic(state_path, state)
    runtime = (scripts / 'cell_lct_cached_runtime.jsx').read_text(encoding='utf-8-sig')
    def call(config):
        script = 'var CELL_LCT_CACHED_CONFIG=' + json.dumps(config, ensure_ascii=True) + ';\n' + runtime
        result = (invoke_mac(script, work, timeout_seconds=86400)
                  if config['operation'] == 'trace' else invoke_mac(script, work))
        if not result.startswith('OK|'):
            raise RuntimeError('Unexpected Illustrator response: ' + result[:300])
        return result
    last_save = time.monotonic()
    def save():
        result = call(dict(operation='save',targetDocumentName=state['target_document'],outputAi=str(job/(args.job_name+'.ai'))))
        if '|documentName=' in result:
            state['target_document'] = result.split('|documentName=',1)[1]
            builder.write_json_atomic(state_path,state)
    if speed is not None:
        geometry_path = work / 'trace-geometry.json'
        write_trace(cache, geometry_path, mac_display_size())
        cancel_path = args.stop_file or work / f'trace-stop-{uuid.uuid4().hex}.flag'
        state['trace_in_progress'] = True
        builder.write_json_atomic(state_path, state)
        print(f"ILLUSTRATOR_TRACE_READY|cancel_file={cancel_path}", flush=True)
        result = call(dict(
            operation='trace', targetDocumentName=state['target_document'],
            targetLayerName=state['target_layer'], rootGroupName=state['root_group_name'],
            cachePath=str(work/'geometry-cache.json'), traceGeometryPath=str(geometry_path),
            tracePlacementPath=str(work/'trace-placement.json'),
            traceRuntimePath=str(scripts/'cell_lct_trace.jsx'), cancelFile=str(cancel_path),
            cursorRuntimePath=str(scripts/'cell_lct_cursors.jsx'),
            placement='center', maxWidthFraction=.72, maxHeightFraction=.78,
            maxCursorCmPerSecond=speed,
        ))
        if not result.startswith('OK|mode=trace|'):
            raise RuntimeError('Unexpected Illustrator tracing response: ' + result[:300])
        for batch in state['batches']:
            batch['completed'] = True
        builder.write_json_atomic(state_path, state)
        print("ILLUSTRATOR_TRACE_COMPLETE|" + result, flush=True)
    else:
        for batch in state['batches']:
            # Reconcile actual named objects on resume: the runtime skips existing
            # atoms, but rebuilds objects lost since the last native save.
            payload = work / 'current-batch.json'
            builder.write_json_atomic(payload, {'viewBox':cache['view_box'], 'atoms':[cache['atoms'][i] for i in batch['atom_indices']]})
            config = dict(operation='draw',batchJsonPath=str(payload),targetDocumentName=state['target_document'],
                          cursorRuntimePath=str(scripts/'cell_lct_cursors.jsx'),totalAtoms=len(cache['atoms']),
                          targetLayerName=state['target_layer'],rootGroupName=state['root_group_name'],batchGroupName=batch['group_name'],
                          placement='center',maxWidthFraction=.72,maxHeightFraction=.78,delayMs=0)
            if args.stop_file:
                if args.stop_file.exists():
                    raise RuntimeError('Presentation stopped')
                config.update(cancelFile=str(args.stop_file.resolve()), redrawEvery=4, delayMs=8)
            call(config)
            batch['completed'] = True
            builder.write_json_atomic(state_path, state)
            print(f"DRAW|batch={batch['index']+1}/{len(state['batches'])}",flush=True)
            if time.monotonic()-last_save >= 60:
                save()
                last_save=time.monotonic()
    call(dict(operation='normalize',targetDocumentName=state['target_document'],targetLayerName=state['target_layer'],rootGroupName=state['root_group_name'],batchGroupNames=[b['group_name'] for b in state['batches']]))
    save()
    call(dict(operation='export',targetDocumentName=state['target_document'],outputPng=str(job/(args.job_name+'.png'))))
    if not all((job/(args.job_name+suffix)).is_file() for suffix in ('.ai','.png')):
        raise RuntimeError('Illustrator did not create the requested AI and PNG files')
    if speed is not None:
        state['trace_in_progress'] = False
        builder.write_json_atomic(state_path, state)
    print(json.dumps({'ok':True,'ai':str(job/(args.job_name+'.ai')),'png':str(job/(args.job_name+'.png'))}))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
