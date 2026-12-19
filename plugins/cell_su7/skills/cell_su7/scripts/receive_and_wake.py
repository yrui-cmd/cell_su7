"""One-job Python receiver. No scheduler, no second upload, no background drawing."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid

SCRIPTS = Path(__file__).resolve().parent
STATE = 'receive-state.json'


def read(root):
    return json.loads((Path(root)/STATE).read_text(encoding='utf-8'))


def save(root, state):
    temp = Path(root)/'receive-state.tmp'
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(Path(root)/STATE)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@contextmanager
def lock(root, name):
    with (Path(root)/name).open('a+b') as stream:
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def api(action, **arguments):
    if arguments.pop('gradient_tracing', False):
        import gradient_tracing
        return gradient_tracing.api(action, **arguments)
    # All credentials remain inside the existing platform adapter.
    if os.name == 'nt':
        command = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                   str(SCRIPTS/'xiaomiao.ps1'), action]
        names = {'image_path':'-ImagePath', 'image_id':'-ImageId', 'output_path':'-OutputPath'}
    else:
        command = [sys.executable, str(SCRIPTS/'xiaomiao.py'), action]
        names = {key:'--'+key.replace('_','-') for key in arguments}
    for key, value in arguments.items():
        command.extend([names[key], str(value)])
    result = subprocess.run(command, capture_output=True, timeout=120,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise RuntimeError('Adapter '+action+' failed; original job retained')
    if action == 'download':
        return {'ok':True}
    return json.loads(result.stdout.decode('utf-8-sig'))


def bridge_for(thread_id):
    from desktop_bridge import Bridge
    return Bridge(caller_thread_id=thread_id, submit_thread_ids=[thread_id], rpc_timeout=25)


def origin(bridge, thread_id):
    doc = bridge._desktop_tool('read_thread', {'threadId':thread_id, 'turnLimit':1,
                              'includeOutputs':False, 'maxOutputCharsPerItem':0})
    if doc.get('thread', {}).get('id') != thread_id:
        raise RuntimeError('Original chat identity could not be verified')
    return doc['thread']


def probe(thread_id):
    bridge = bridge_for(thread_id)
    try:
        origin(bridge, thread_id)
        if 'send_message_to_thread' not in bridge._available_tools:
            raise RuntimeError('Desktop wake tool unavailable')
        return {'desktop_reachable':True, 'origin_thread':thread_id, 'sends_performed':0}
    finally:
        bridge.close()


def prepare(root, *, thread_id, application, image=None, image_id=None, text_manifest=None,
            credits=1, approve_high_cost=False, authorize_wake=False, call=api,
            mode=None, max_cursor_cm_per_second=None, gradient_tracing=False, foreground=False,
            input_pptx=None, slide_index=0):
    from path_speed import playback_speed

    root = Path(root).resolve()
    if foreground:
        if not gradient_tracing or authorize_wake or thread_id is not None:
            raise ValueError('Invalid foreground receiver options')
    else:
        if not authorize_wake:
            raise ValueError('Original-chat wake authorization required')
        thread_id = str(uuid.UUID(thread_id))
    if image_id and image_id.startswith('hdimg_'):
        gradient_tracing = True
    speed = playback_speed(application, mode, max_cursor_cm_per_second,
                           gradient_tracing=gradient_tracing)
    if gradient_tracing:
        import gradient_tracing as hd
        if image_id and not hd.JOB_ID.fullmatch(image_id):
            raise ValueError('Invalid gradient recognition id')
        credits = hd.CREDITS
    if credits < 1 or (credits > 1 and not approve_high_cost and not (gradient_tracing and image_id)):
        raise ValueError('CREDIT_CONFIRM_REQUIRED')
    if image_id and not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', image_id):
        raise ValueError('Invalid existing image id')
    root.mkdir(parents=True, exist_ok=True)
    with lock(root, 'submit.lock'):
        if (root/STATE).exists():
            old = read(root)
            if old['thread_id'] != thread_id or old['application'] != application:
                raise ValueError('Existing job belongs to a different chat or backend')
            if old.get('gradient_tracing', False) != gradient_tracing:
                raise ValueError('Existing job uses a different recognition service')
            if mode is not None and (old.get('drawing_mode', 'quick') != mode or
                                     old.get('max_cursor_cm_per_second') != speed):
                raise ValueError('The original drawing options remain bound to this job')
            if image_id and old.get('image_id') != image_id:
                raise ValueError('Existing image id mismatch')
            if image and old.get('input_sha256') != digest(image):
                raise ValueError('Input changed; existing job retained')
            if not old.get('image_id'):
                raise ValueError('Upload acknowledgement unknown; reconcile before retry, do not re-upload')
            return old
        if not image_id and not image:
            raise ValueError('Prepared image or existing image id required')
        state = {'thread_id':thread_id, 'application':application, 'image_id':image_id,
                 'wake_authorized':authorize_wake, 'wake_state':'disabled' if foreground else 'pending',
                 'nonce':uuid.uuid4().hex,
                 'status':'waiting' if image_id else 'submitting', 'created_at':time.time(),
                 'output_svg':str(root/'received-vector.svg'), 'estimated_credits':credits}
        if input_pptx:
            if application != 'ppt' or not foreground:
                raise ValueError('An input deck requires a foreground PowerPoint job')
            deck = Path(input_pptx).resolve()
            state.update(input_pptx=str(deck), input_pptx_sha256=digest(deck), slide_index=slide_index)
        if mode is not None:
            state['drawing_mode'] = mode
        if speed is not None:
            state['max_cursor_cm_per_second'] = speed
        if image:
            image = Path(image).resolve()
            state['input_sha256'] = digest(image)
            saved_input = root/('recognition-input'+image.suffix)
            if image != saved_input:
                shutil.copy2(image, saved_input)
            state['input_image'] = str(saved_input)
        if text_manifest:
            target = root/'text-manifest.json'
            if Path(text_manifest).resolve() != target:
                shutil.copy2(text_manifest, target)
            state['text_manifest'] = str(target)
        upload_options = {}
        if gradient_tracing:
            state['gradient_tracing'] = True
            if not image_id:
                hd.check_input(saved_input)
                hd.check_balance(call('balance', gradient_tracing=True))
                state['idempotency_key'] = uuid.uuid4().hex
                upload_options = dict(gradient_tracing=True, approve_high_cost=approve_high_cost,
                                      idempotency_key=state['idempotency_key'])
        save(root, state)  # Durable before any potentially charged request.
        if not image_id:
            try:
                reply = call('upload', image_path=state['input_image'], **upload_options)
                returned = reply.get('image_id')
                if not isinstance(returned, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', returned):
                    raise ValueError('Missing image id')
                if gradient_tracing:
                    if not hd.JOB_ID.fullmatch(returned):
                        raise ValueError('Unexpected gradient recognition receipt')
                    state['result_url'] = hd.result_path(returned, url=reply.get('result_url'))
                    state['result_file_url'] = hd.result_path(returned, download=True, url=reply.get('result_file_url'))
                    for key in ('credits_left', 'charged_credits'):
                        if type(reply.get(key)) is int and reply[key] >= 0:
                            state[key] = reply[key]
                state.update(image_id=returned, status='waiting')
                save(root, state)
            except Exception:
                state['status'] = 'submit_unknown'
                save(root, state)
                raise
        return state


def receive(root, state, call=api):
    if not state.get('image_id'):
        raise ValueError('Missing Xiaomiao job ID. Cannot use a local substitute.')
    if state.get('svg_sha256'):
        if state.get('remote_status') != 'completed':
            raise ValueError('Xiaomiao has not confirmed completion')
        if digest(state['output_svg']) != state['svg_sha256']:
            raise ValueError('Received SVG hash changed')
        return True
    options = {}
    if state.get('gradient_tracing'):
        options.update(gradient_tracing=True, url=state.get('result_url'))
    reply = call('status', image_id=state['image_id'], **options)
    if reply.get('image_id', state['image_id']) != state['image_id']:
        raise ValueError('Xiaomiao returned a different job ID')
    state['remote_status'] = reply.get('status')
    if reply.get('status') in {'failed','expired','rejected'}:
        state['status'] = 'attention'
        save(root, state)
        raise ValueError('Remote job ended without a usable result')
    if reply.get('status') != 'completed':
        save(root, state)
        return False
    temp = Path(root)/f'received-vector-{uuid.uuid4().hex}.part.svg'
    expected_hash = None
    if state.get('gradient_tracing'):
        result = reply.get('result') or {}
        options['url'] = reply.get('result_file_url') or result.get('download_url') or state.get('result_file_url')
        expected_hash = result.get('sha256')
    call('download', image_id=state['image_id'], output_path=temp, **options)
    if expected_hash and digest(temp) != expected_hash:
        raise ValueError('Downloaded SVG hash mismatch')
    from validate_vector_svg import audit_svg
    audit = audit_svg(temp, strict_ids=False, allow_raster=False)
    (Path(root)/'received-vector-audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')
    if audit['status'] != 'PASS':
        raise ValueError('Downloaded result failed vector validation')
    temp.replace(state['output_svg'])
    state.update(status='ready', svg_sha256=digest(state['output_svg']),
                 credits_left=reply.get('credits_left', state.get('credits_left')), received_at=time.time())
    save(root, state)
    return True


def wake(root, state, bridge_factory=bridge_for):
    if (Path(root)/'stop.request').exists():
        return False
    if state['wake_state'] in {'sent','acknowledged','uncertain'}:
        return True
    if state['wake_state'] == 'sending':
        state.update(wake_state='uncertain', status='wake_uncertain')
        save(root, state)
        return True
    if not state.get('wake_authorized') or not state.get('svg_sha256'):
        raise ValueError('Cannot wake before verified receipt and authorization')
    if digest(state['output_svg']) != state['svg_sha256']:
        raise ValueError('Received SVG hash mismatch')
    bridge = bridge_factory(state['thread_id'])
    try:
        thread = origin(bridge, state['thread_id'])
        status = thread.get('status') or {}
        kind = status.get('type') if isinstance(status, dict) else status
        if kind in {'active','inProgress','running'}:
            return False
        if (Path(root)/'stop.request').exists():
            return False
        next_step = (
            "本单渐变描摹需要现场绘制。先核对用户是否已停止或明确只要文件。"
            "正常运行 ack 会自动恢复文字、校验 Master SVG 并启动所选现场演示，等演示结束再交付。"
            "仅收到 SVG、生成文件或已读回执均不代表演示完成。中断后仅续演本单，不重新识别。"
            if state.get('gradient_tracing') else
            "若有 text-manifest，先恢复可编辑文字并校验 Master SVG。"
            "按已选后端和展示方式交付。drawing_mode 为 anime 时，用核验后的 Master SVG 生成动漫图画图 MP4。"
        )
        prompt = (f"cell_su7 的 Python 接收器已收到并校验原任务 {state['image_id']} 的矢量结果。\n"
                  f"任务目录：{Path(root).resolve()}\n接续标记：{state['nonce']}\n"
                  f"先按 {SCRIPTS.parent/'SKILL.md'} 的原对话接续规则处理。"
                  "按技能的用户可见进度规则，从本次实际步骤继续。正常进度只发一句“第 N 步，正在做某事。”"
                  "第 3 步整理可编辑文件，第 4 步现场绘制或制作视频，第 5 步检查保存。"
                  "只报实际发生的动作，每步最多主动报一次。不复述内部回执、任务号、命令、耗时或技术统计。"
                  "读取 receive-state.json，核对原对话、任务编号、SVG摘要，并运行 receive_and_wake.py ack。"
                  "普通和渐变都必须使用本单小描结果，保留原件，可在副本上补描，不得直接本地代做。"
                  f"{next_step}"
                  "只使用已收到的结果，不重新上传、不重复去水印、不重复扣费、不创建定时任务。"
                  "如果用户后来要求停止，保留结果并停止绘图。")
        state.update(wake_state='sending', status='wake_sending')
        save(root, state)
        try:
            reply = bridge.submit(state['thread_id'], prompt)
            if not reply.get('queued') or reply.get('thread_id') != state['thread_id']:
                raise RuntimeError('No matching wake acknowledgement')
        except Exception:
            state.update(wake_state='uncertain', status='wake_uncertain')
            save(root, state)  # Never blindly resend an ambiguously acknowledged message.
            return True
        state.update(wake_state='sent', status='wake_sent', wake_sent_at=time.time())
        save(root, state)
        return True
    finally:
        bridge.close()


def worker(root, timeout=86400, interval=15, *, resume_foreground=False):
    root = Path(root).resolve()
    with lock(root, 'receiver.lock'):
        if resume_foreground:
            state = read(root)
            if (state['wake_state'] == 'disabled' and state.get('image_id')
                    and state['status'] == 'attention'
                    and state.get('remote_status') not in {'failed', 'expired', 'rejected'}):
                state['status'] = 'waiting'
                save(root, state)
        deadline = time.monotonic()+timeout
        failures = 0
        while time.monotonic() < deadline:
            state = read(root)
            if (root/'stop.request').exists():
                state['status']='stopped';save(root,state);return state
            if state['wake_state'] in {'sent','acknowledged','uncertain'}:
                return state
            if state['status'] in {'attention','submit_unknown'}:
                return state
            try:
                if receive(root, state) and (state['wake_state'] == 'disabled' or wake(root, state)):
                    return read(root)
                failures = 0
            except Exception as error:
                failures += 1
                state['last_error'] = type(error).__name__
                permanent_error = state.get('gradient_tracing') and isinstance(error, ValueError)
                if failures >= 12 or state['status']=='attention' or permanent_error:
                    state['status']='attention';save(root,state);return state
                save(root,state)
            # Polling is inside this one Python process, not a scheduled task/chat turn.
            for _ in range(max(1, interval)):
                if (root/'stop.request').exists(): break
                time.sleep(1)
        state=read(root);state.update(status='attention',last_error='ReceiverTimeout');save(root,state)
        return state


def launch(root):
    command=[sys.executable, str(Path(__file__).resolve()), 'worker', '--job-dir', str(Path(root).resolve())]
    kwargs={'stdin':subprocess.DEVNULL, 'stdout':subprocess.DEVNULL, 'stderr':subprocess.DEVNULL}
    if os.name=='nt':
        kwargs['creationflags']=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    else:
        kwargs['start_new_session']=True
    return subprocess.Popen(command, **kwargs).pid


def main():
    from path_speed import trace_speed

    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['start','worker','status','stop','resume','ack','probe'])
    p.add_argument('--job-dir',type=Path)
    p.add_argument('--thread-id',default=os.environ.get('CODEX_THREAD_ID'))
    p.add_argument('--application',choices=['ppt','ai'])
    p.add_argument('--mode',choices=['quick','trace','anime'])
    p.add_argument('--max-cursor-cm-per-second',type=trace_speed)
    p.add_argument('--input-image',type=Path)
    p.add_argument('--image-id')
    p.add_argument('--text-manifest',type=Path)
    p.add_argument('--estimated-credits',type=int,default=1)
    p.add_argument('--approve-high-cost',action='store_true')
    p.add_argument('--gradient-tracing', action='store_true', help=argparse.SUPPRESS)
    p.add_argument('--authorize-wake',action='store_true')
    p.add_argument('--nonce')
    p.add_argument('--file-only', action='store_true', help='Acknowledge only when the user explicitly declined playback')
    a=p.parse_args()
    if a.file_only and a.action != 'ack': p.error('--file-only requires ack')
    if a.action=='probe':
        result=probe(a.thread_id)
    else:
        if not a.job_dir: p.error('--job-dir is required')
        root=a.job_dir.resolve()
        if a.action=='start':
            if not a.authorize_wake: p.error('--authorize-wake is required')
            if not a.application and a.mode != 'anime': p.error('--application is required for native drawing')
            if (a.estimated_credits>1 or (a.gradient_tracing and not a.image_id)) and not a.approve_high_cost:
                p.error('CREDIT_CONFIRM_REQUIRED')
            probe(a.thread_id)  # Fail before upload if the actual desktop bridge is unavailable.
            result=prepare(root,thread_id=a.thread_id,application=a.application,image=a.input_image,
                           image_id=a.image_id,text_manifest=a.text_manifest,credits=a.estimated_credits,
                           approve_high_cost=a.approve_high_cost,authorize_wake=a.authorize_wake,
                           mode=a.mode,max_cursor_cm_per_second=a.max_cursor_cm_per_second,
                           gradient_tracing=a.gradient_tracing)
            result={**result,'receiver_pid':launch(root)}
        elif a.action=='worker':
            result=worker(root)
        else:
            result=read(root)
            if (a.action!='status' and result.get('wake_state') != 'disabled'
                    and a.thread_id!=result['thread_id']):
                raise ValueError('Only the original chat may control this receiver')
            if a.action=='status' and (root/'presentation.json').is_file():
                result['presentation'] = json.loads((root/'presentation.json').read_text(encoding='utf-8'))
            if a.action=='stop':
                (root/'stop.request').write_text('User stopped this job',encoding='utf-8')
                result={'stop_requested':True,'image_id':result['image_id']}
            elif a.action=='resume':
                if not result.get('image_id'):
                    raise ValueError('Reconcile unknown submission before resume')
                if result['wake_state'] in {'sending','uncertain'}:
                    raise ValueError('Reconcile existing wake message before resume')
                (root/'stop.request').unlink(missing_ok=True)
                result['status']='ready' if result.get('svg_sha256') else 'waiting'
                save(root,result)
                foreground = result['wake_state'] == 'disabled' and (
                    result.get('application') or result.get('drawing_mode') == 'anime')
                acknowledged = result.get('svg_sha256') and (root/'wake-received.json').exists()
                if (result.get('gradient_tracing') and (foreground or acknowledged)
                        and not (root/'file-only.request').exists()):
                    from present_recognition import present
                    if not result.get('svg_sha256'):
                        result = worker(root, resume_foreground=True)
                    if result.get('svg_sha256'):
                        result = present(root, thread_id=a.thread_id)
                else:
                    result={**result,'receiver_pid':launch(root)}
            elif a.action=='ack':
                if not a.nonce or a.nonce!=result['nonce']:
                    raise ValueError('Wrong continuation nonce')
                if (root/'stop.request').exists() or result.get('status') == 'stopped':
                    raise ValueError('Stopped. Keep the existing job.')
                if not result.get('wake_authorized') or not a.thread_id:
                    raise ValueError('Original chat authorization required')
                if result.get('remote_status') != 'completed' or not result.get('image_id'):
                    raise ValueError('No completed Xiaomiao receipt')
                if digest(result['output_svg'])!=result.get('svg_sha256'):
                    raise ValueError('Received SVG hash mismatch')
                (root/'wake-received.json').write_text(json.dumps({'nonce':a.nonce,'thread_id':a.thread_id}),encoding='utf-8')
                reply={'acknowledged':True,'image_id':result['image_id']}
                if a.file_only:
                    (root/'file-only.request').write_text('Playback declined', encoding='utf-8')
                if result.get('gradient_tracing') and not (root/'file-only.request').exists():
                    from present_recognition import present
                    reply['presentation'] = present(root, thread_id=a.thread_id)
                result=reply
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
