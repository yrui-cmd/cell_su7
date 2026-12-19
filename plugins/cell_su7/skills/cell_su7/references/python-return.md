# Python 接收后唤醒原对话

不创建 Codex automation/heartbeat、cron、Windows 计划任务或定时聊天。等待属于该任务的后台 Python 进程：查询原任务、下载、校验、保存结果，确认接收后调用桌面公开的 `send_message_to_thread` 接续原对话。不要用独立 `codex exec/resume` 会话冒充原聊天。

## 对话进度

按 [SKILL.md 的用户可见进度规则](../SKILL.md#用户可见进度)只发当前步骤和动作。第 2 步从提交到等待结果只主动报一次。轮询状态不变时保持安静。后台回传后从第 3 步的实际工作继续，直接重播时从第 4 步开始。第 5 步检查保存后再交付。回执、命令、技术统计和中间文件留在内部。需要确认或遇到阻塞时简短说明。

## 提交与接收

图片及文字清理、可选去水印和额度确认仍按原流程进行；去水印结果必须真实下载并检查后才提交识别。以下后台入口只负责识别阶段，不新增去水印调用。

在支持桌面唤醒的环境默认使用：

```text
python scripts/run_cell_su7.py --input-image 已核验图片.png --text-manifest text.json --output-root 输出目录 --application ppt --background --thread-id 原对话ID --authorize-wake
```

无文字时省略 `--text-manifest`。Illustrator 使用 `--application ai`，细节描摹可加 `--mode trace` 和更低的 `--max-cursor-cm-per-second`。第三种展示「动漫图画图」传 `--mode anime`，只交付视频时省略 `--application`。接收状态会保存展示方式和已选后端。预计超过 1 额度沿用原来的真实确认并加 `--approve-high-cost`。`--authorize-wake` 表示本任务已获原对话接续授权。

普通识别使用小描 `POST /api/images`。普通和渐变都要求真实小描回执与校验通过的原始 SVG。未取得结果时禁止本地代做。取得后可在副本上补描，保留小描原件。

仅对已明确选用并确认每张 5 额度的渐变描摹任务，给图片入口追加 `--gradient-tracing --approve-high-cost`，PowerShell 对应 `-GradientTracing -ApproveHighCost`。图片仅提交到 `POST /api/hd-images`，客户确认前不探测高清队列、不上传。不要在客户菜单或报价里展示接口。按已授权范围逐张处理，不并行试单，不自动重提或切换接口。此开关不用于已有 SVG 或重播。

渐变任务在提交前就保存应用和展示方式。PowerPoint 和 Illustrator 都可用 `--mode quick` 或 `--mode trace`，细节描摹默认限速 3 厘米/秒，也可用 `--max-cursor-cm-per-second` 调低。未指定时使用快速描摹。前台主入口在同一个任务目录接收并直接启动现场演示。旧版低层 `vectorize_xiaomiao.py` 只负责接收，原回执在输出 SVG 旁的 `.recognition` 目录，使用原输入和同一输出路径恢复，取得结果后继续现场绘制。

保留原始 SVG 和 Master SVG。原生绘制支持常见的本图内线性渐变、同心径向渐变以及色标透明度。遇到不支持的填充时保留本单原件，说明具体限制和未完成的演示。可以在副本上做必要补描并复核，禁止擅自改纯色、栅格化或重新收费识别。

入口先只读检查桌面通道，再保存输入副本、清单、原对话及提交状态，随后只提交一次，记录真实 `image_id`。网络超时导致上传回执未知时停在 `submit_unknown`，先核对原请求，不再次上传。返回任务目录后结束等待轮次；由 Python 接收，不让助手或其他代理继续轮询。

若已有识别任务编号，**不再上传**，用以下方式接收：

```text
python scripts/receive_and_wake.py start --job-dir 原任务接收目录 --image-id 已有任务ID --application ppt --thread-id 原对话ID --authorize-wake
```

需要恢复文字时同时传原 `--text-manifest`。保存画布坐标，不改写原manifest。后续恢复直接 `resume --job-dir 原目录 --thread-id 原对话ID`，不能重新运行新图片入口。每个目录只有一个接收进程锁。

## 确认收到的条件

- 远端已完成，真实SVG已下载到临时文件；通过 `validate_vector_svg`，不是栅格包装或损坏文本。
- 原始SVG落盘为 `received-vector.svg`，保存SHA-256和真实 `credits_left`，才标记 `ready`。
- Python确认原对话身份；对话忙时在本进程内稍后重试，空闲后发送一次接续消息。发送前持久化 `sending`；确认后标 `sent`。超时或回执未知标 `uncertain`，不盲目重发。
- 文件接收失败、桥接不可用等保留原单。接收最多24小时，连续异常最多12次，之后记 `attention`；不得声称已收到或已唤醒。桥接失败不得悄悄退回定时任务。

## 原对话继续

接续消息不是新的绘图要求；读取本任务 `receive-state.json`，核对当前thread、原任务ID、nonce和SVG摘要，检查用户后续是否要求停止。确认后运行：

```text
python scripts/receive_and_wake.py ack --job-dir 原目录 --thread-id 原对话ID --nonce 接续标记
```

### 渐变描摹回传后的现场绘制

- 后台进程只收件和通知。收到接续消息后，先核对原聊天与任务，再检查是否叫停。正常执行上面的 `ack` 会调用 `present_recognition.py`，按保存的文字清单恢复文字，检查 Master SVG 并启动现场演示。前台主入口已自动执行同一流程。不要再启动第二次。
- Windows PowerPoint 先生成可编辑成稿，再在新副本中用 `ppt_swarm_playback.py` 全屏前置演示。快速描摹对应 `drag`，细节描摹对应 `trace`。失焦会暂停，必要时根据 `window-ready.json` 将确切的演示窗口前置。已有多页文件只演示新画的内容。交付原生可编辑成稿，勿把空白的初始副本当成品。
- Illustrator 必须先有已打开的目标文档。用原文档和图层继续原生绘制，检查 AI 和 PNG。选动漫图画图时从 Master 生成 MP4，通过 ffplay 全屏播放。仅选视频时不另开编辑器。
- 检查 `presentation.json` 的 `status`。只有 `completed` 表示本次演示完成。若窗口不可用或中断，说明实际进度，保留成稿。具备演示条件后执行 `python scripts/receive_and_wake.py resume --job-dir 原目录 --thread-id 原对话ID`。它复用已校验结果，已完成的回执不会触发重复演示。明确要求重播时按相应应用的复播流程使用原成稿。
- 用户明确只要文件时才给 `ack` 加 `--file-only`，再按所选格式交付。若用户叫停，执行 `stop`，等待用户要求继续。任何时候都不得为演示或重播新建识别订单。

### 普通任务或明确只交付文件

有 `text-manifest.json` 时，用 `merge_live_text.py` 将文字恢复到新的 Master SVG，保留下载原件。继续核验 Master SVG，再按已选后端保存可编辑文件。Illustrator 细节描摹沿用记录的限速。`drawing_mode` 为 `anime` 时，按 [动漫图画图流程](anime-playback.md) 用完成的 Master SVG 生成 MP4。所有接续和重播都复用本单收到的路径。用户要求停止时，执行 `stop --job-dir 原目录 --thread-id 原对话ID`，等用户明确要求后才 `resume`。

`status --job-dir 原目录` 仅看本地状态。`probe --thread-id 原对话ID` 仅检验桌面连接，不发消息、不收费。Windows桌面管道可本机验证；其他平台只有实际可用桌面通道时才能宣称自动接续可用，否则保留结果并说明限制。
