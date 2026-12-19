---
name: cell_su7
description: Reconstruct images with Xiaomiao as editable PowerPoint or Illustrator artwork with live text. Use for cell_su7, image-to-vector reconstruction, and quick tracing, detailed tracing, or anime drawing (动漫图画图) playback from recognized SVGs.
---

# cell_su7

`original image -> text manifest + model-cleaned image -> optional confirmed cell_no_ai processing -> path-return SVG -> live text restoration -> PPT / Illustrator`

## 用户可见进度

普通识别、渐变描摹、后台接续及重播都遵守同一规则。正常进度每次只发一句“第 N 步，正在做某事。”只说当前实际动作。每步最多主动报一次。等待、轮询和重试不刷屏。用户主动问进度时，直接按当前步骤回答。

| 步骤 | 对应工作 | 单句示例 |
| --- | --- | --- |
| 1 | 准备原图、记录文字、去字与检查、按需去水印 | 第 1 步，正在处理原图。 |
| 2 | 提交小描并等待识别结果 | 第 2 步，小描正在识别路径。 |
| 3 | 恢复文字、整理图形、制作可编辑文件 | 第 3 步，正在制作可编辑 PPT。 |
| 4 | 在所选应用现场绘制，或制作所选视频 | 第 4 步，正在现场绘制。 |
| 5 | 核对结果、保存交付文件 | 第 5 步，正在检查并保存文件。 |

按实际动作替换示例。已确认渐变描摹并开始处理时可说“第 2 步，小描正在进行渐变描摹。”恢复文字时可说“第 3 步，正在恢复可编辑文字。”制作视频时可说“第 4 步，正在生成视频。”跳过未执行的步骤。后台接续从实际步骤继续，已收到结果不重报第 2 步。演示尚未开始时不得宣称正在演示。

进度中不写技术细节、统计数字、任务号、回执、路径、命令、日志、耗时、预计时间、余额、笑话或下一步计划。不转述工具提示，不提前发送中间文件。必要的选项、费用确认和实际阻塞单独简短说明。用户要求详情时再按需提供。最终交付按下文规定执行。

## Choose a presentation type

1. **快速描摹 (Quick tracing)**. Use PowerPoint drag preview or Illustrator batch drawing. This is the native default.
2. **细节描摹 (Detailed tracing)**. Follow each contour at the moving cursor tip, with the native per-cursor speed limit.
3. **动漫图画图 (Anime drawing)**. On a clean canvas, reveal a pale draft, ink the contours, fill color regions, and hold the finished artwork in an MP4. Use [references/anime-playback.md](references/anime-playback.md).

The third choice applies at presentation time. For a new raster image, finish the same Xiaomiao recognition, receipt validation and live text restoration first. Reuse the completed Master SVG when the recognized result already exists. A request for only this MP4 can omit the editable application. Add the selected editable backend when the user also needs PPTX or AI.

## Image recognition

**图片描摹必须先走小描。** 普通识别和渐变描摹都必须取得同一张图对应的小描任务号和真实矢量结果，下载并校验原始 SVG 后才能出图或展示。快速描摹、细节描摹、动漫图画图都遵守此规则。请求失败、超时、余额不足或未取得有效结果时，保留原任务并说明进度或失败原因。禁止绕过小描，直接本地生成一份图或路径替代识别结果。不得把本地生成的 SVG 冒充已识别结果交给其他入口。

拿到并校验小描结果后，可以在副本上本地补描、修复细节、恢复文字和整理图层。保留原始 SVG 和回执。已有同图小描结果可以复用。用户直接提供的现成 SVG 可用于编辑或展示，不能用这个入口跳过新位图的小描识别。

1. Preserve the original image. For images containing text, read [references/text-workflow.md](references/text-workflow.md), transcribe the original lettering and positions into a text manifest, then use an available image-editing model to remove only the lettering. No specific provider or model, including Image 2, is required.
2. Compare the cleaned image against the original: keep the full canvas, layout, shapes, connectors, colors, line weights and proportions unchanged. If the model changes non-text content, correct the cleanup before path recognition; do not claim unchanged graphics without inspection.
3. For editable output, respect the user's choice of PPT or Adobe Illustrator. If unspecified, ask `用 PPT 还是 Adobe Illustrator？` before a paid request. For anime drawing video alone, the completed Master SVG is sufficient.
4. Before submitting the verified cleaned image, follow [references/optional-no-ai.md](references/optional-no-ai.md): ask whether to use the additional 1-credit cell_no_ai treatment unless the user already explicitly accepted or declined it for this image. If yes, wait for and download the actual cell_no_ai result, verify it, and submit that returned image directly for path recognition. If no, submit the verified cleaned image directly. Use the bundled API adapter; do not add a resolution-enhancement step. Pass the original text manifest to the image entrypoint so the returned vector geometry receives live SVG text before native drawing. Preserve raw vector output for inspection. A text-free image can use the same entrypoint without a manifest; original-with-text direct recognition is only an explicitly requested alternative.
5. Validate the Master SVG, then follow the selected editable backend and presentation type. An approved completed SVG can enter post-processing directly. Allocate the next `shibielujingN` basename with the bundled allocator.

### 识别方式（内部规则）

默认只用普通识别。常规菜单、报价、首次询问、批处理和交付时都不展示或推荐「渐变描摹」。图片含渐变，或客户只说“更好看”“再清楚点”“重新画”，都继续用普通流程。优先复用已识别的结果。

客户主动点名时可直接说明。只有客户明确指出普通结果的渐变过渡或三维立体感仍不满足要求，并要求进一步提高保真度时，才可简短提一次。可说“渐变描摹对渐变过渡和三维明暗的识别更强，每张 5 额度，上传成功即扣费。”不提供语义图层或三维模型。未选、拒绝或未答复时不升级，不再追问。

仅在客户明确选用并确认本次图片范围和费用后，按 [接收说明](references/python-return.md) 启用。每张识别总价 5 额度，单独选择的去水印另计。普通识别授权、去水印授权和展示方式选择均不授权升级。只切换图片识别接口，保留原文字处理和三种展示方式。

**渐变描摹回传后要现场绘制。** 拿到 SVG、生成 PPTX 或导出预览均不能当作演示完成。前台图片入口会自动继续。后台任务回到原聊天后，核对本单回执、原始 SVG 和用户有无叫停，再按[接续流程](references/python-return.md)执行 `ack`。它会恢复可编辑文字、核验 Master SVG，并按已选应用和方式自动演示一次。确认演示结束后再交付，不额外收费。

- 没选展示方式时用快速描摹。已选细节描摹时沿用原限速，每个鼠标最多 3 厘米/秒。两种多鼠标演示都固定画面，绘制中不跟随鼠标缩放、不平移。Windows PowerPoint 用独立副本全屏前置，12 个鼠标按顺序分段绘制，完成各自任务后消失。Illustrator 在已打开的目标文档里前置绘制。明确选了动漫图画图时按第三种方式生成并播放 MP4。
- 仅用户明确只要文件时跳过演示。用户叫停时立刻停止。桌面不可用、未取得前台焦点或演示中断时，保留文件并说明尚未演示完成，从原任务继续，不换应用、不重新识别、不重复扣费。

## Python result return (no scheduled tasks)

For remote recognition, follow [references/python-return.md](references/python-return.md). Use the background Python receiver to save the original job ID, download and validate the actual SVG, then wake the same chat once through the live desktop bridge. Do not create Codex automations/heartbeats, cron jobs, Windows scheduled tasks or repeated assistant polling. Resume drawing in the original chat only after verified receipt; never resubmit to recover a download or wake failure. This changes waiting/return only, not the image-cleanup, optional no-ai choice, credits, or drawing backend. Existing stopped jobs remain stopped.

## Required installation dependency

`cell_no_ai` is required and remains independently callable. Before each new cell_su7 task, automatically run `python scripts/sync_cell_no_ai.py` using the configured runtime, then read the updated sibling `cell_no_ai/SKILL.md`. Installation runs the same check. Use the official repository main branch as the current source, including changes newer than release ZIPs. Do not wait for the user to remind you, and do not repeatedly check during the same job. Respect current cell_no_ai workflow and opening notices rather than copying old rules into this skill.

The synchronizer backs up changed skill files, preserves credentials and unrelated files, and records the upstream revision. It accepts `--destination` for custom skill roots. If a network check fails, retry or resolve it; never claim the dependency is current without a successful check. Drawing without the optional watermark step may proceed, but resolve the update before a new watermark submission. Dependency updates do not authorize API charges. Existing jobs must still be received using the same job ID.

## Recognition input and text alignment

For yes, use the downloaded and verified no-ai output directly. For no, use the verified cleaned image directly without calling or charging cell_no_ai. Save each stage separately. If the returned image is unreadable or its layout changed, resolve that issue before recognition and retain the existing job; do not resubmit a completed no-ai job merely because a later step failed.

Check that the recognition input preserves the full canvas aspect ratio, layout and alignment. Keep the original text manifest and `source_canvas`; the text-restoration adapter maps source coordinates into the SVG viewBox. If image dimensions differ, retain the original coordinate system and verify proportional alignment; do not replace `source_canvas` alone while retaining old pixel coordinates.

## Preferred playback: graphic dragging and editable text

For native Windows PowerPoint playback, prepare the complete editable PPTX first. Run `scripts/run_ppt_path_playback.ps1 -InputPptx <prepared.pptx> -OutputPptx <new-playback.pptx>` to create a unique preview copy. Use `-Mode Drag` for 快速描摹 (first type) or `-Mode Trace` for 细节描摹 (second type). The native default is 快速描摹.

- **快速描摹** (`-Mode Drag`) starts with a center fan-out and curved approaches. Use alignment guides and handles to expand frames, pictures and groups, and trace straight connectors from their native starts to their ends. Text-bearing frames expand before their text appears.
- **细节描摹** (`-Mode Trace`) starts each pointer on a native contour and draws the outline at its tip. The full native graphic appears when its contour finishes. Each pointer has a default ceiling of 3 cm/s on the displayed preview. Use `-MaxCursorCmPerSecond` for a lower positive limit, for example `-MaxCursorCmPerSecond 2`. Each pointer hides while transferring between disconnected contours.

Fit once before playback. Keep the canvas fixed throughout drawing and focus changes. Never follow the pointers with zoom or pan. Use short colored trails, click rings and at most three lead labels (AI 01–03). Clear the trail between disconnected contours. Both modes split the original path/object sequence into 12 contiguous segments and advance them together. Pointers and their cues disappear as their segments finish. Text appears character by character with Chinese pinyin hints. Cursors share one temporary overlay, native reveals are batched, and glyph commands are cached. Windows playback requires `python-pptx`, `Pillow`, `pypinyin`, `pywin32`.

Prepare the full-screen editor and bring the playback window to the foreground before the first drawing frame. The helper maximizes the application and document, hides the ribbon using PowerPoint's `HideRibbon` state, then fits and freezes the slide scale. Keep live reconstruction in the editor view. If Windows denies the initial foreground request, activate this exact preview through the desktop tool; playback waits while unfocused. Read [references/powerpoint-workflow.md](references/powerpoint-workflow.md) for the optional start gate and replay procedure. `-Windowed` skips full-screen preparation when the user requests the current editor layout.

Run playback in a new isolated copy with a unique filename for each replay. Preserve native paths, compound holes, styles and source depth. The guides, drag rectangles, labels, pointers and text clones are temporary preview objects and are removed before saving. Validate the final content and geometry against the prepared deck. Playback pauses when its window loses foreground focus and resumes when it returns; do not repeatedly force it above the user's other work. Record measured playback time internally. Give timing details only on request. Use `-Mode Visibility` for the previous fastest source-order visibility playback. File-only output remains available when requested or when desktop playback is unavailable.

macOS PowerPoint uses the editable-file backend.

## Native Illustrator playback

In Illustrator, preserve the existing document zoom and center. 快速描摹 previews each native batch with up to 12 colored pointers at a time before committing the missing objects in source order. 细节描摹 splits the full source-order path sequence among up to 12 pointers and extends an outline at each cursor tip. Each pointer is capped at 3 cm/s on the current display. Pointers hide during transfers and disappear as their work ends. See [the Illustrator playback and resume workflow](references/illustrator-workflow.md).

With an approved SVG, use `run_cell_su7.py --input-svg master.svg --application ai --output-root output --mode trace`. Pass `--max-cursor-cm-per-second` for a lower speed. When continuing an image job, use the Illustrator options recorded in `receive-state.json` to draw from the received SVG.

## Drawing routes and the four-platform matrix

Read [references/backends.md](references/backends.md) for platform commands and verification status.
Use [references/platform-contract.json](references/platform-contract.json) for shared defaults; `configure_runtime.py` writes the non-secret `runtime-profile.json`. Existing profiles do not override the fast PPT default.

- **PowerPoint, Windows and macOS:** prepare with fast native OOXML (`run_cell_su7.py --application ppt`), then use the Windows drag playback helper by default where available. It writes all editable shapes in one saved PPTX transaction, preserving source order and compound holes. Use a saved `--input-pptx` with the backend when appending to an existing deck. Windows legacy COM is opt-in for simple, single-contour paths only; it must reject compound paths before drawing.
- **Illustrator, Windows:** use the COM native runtime through `run_cell_lct.ps1` or the cross-platform selector. Keep the open target document and source stacking. 快速描摹 redraws each batch of 20–50 atoms. 细节描摹 redraws each paced frame.
- **Illustrator, macOS:** use `run_illustrator.py` through the selector. AppleScript sends the same JSX runtime to the already-open Illustrator document; retain target document/layer, reconcile actual objects when resuming, save periodically, and export AI/PNG. This route is implemented with mocked bridge tests; do not claim Mac desktop validation until it has run on a Mac.

**Compound paths stay compound.** Outer and inner contours form one native shape; an inner contour can be a hole, not a white object. Never split compound fills into individually filled shapes, including Illustrator error fallback. Nonzero compound winding is preserved in PPT. Even-odd fill needs normalization or explicit rejection before export. Existing caches built with split subpaths must be regenerated from the original SVG.

**Keep actual source depth, back to front.** Bottommost content comes first, then successive foreground layers. SVG/cache arrays run first-to-last; only imported Illustrator collections use reverse traversal. Keep this order within and across batches. Do not send every large or white object to the back: white compound regions may be intentional cutouts. A redundant duplicate means an adjacent identical opaque complete atom; keep its first occurrence, preserving compound contours. Cross-layer repetitions and transparent overlaps are not automatically redundant.

If the canvas or application turns white, read [references/white-overlay-diagnostics.md](references/white-overlay-diagnostics.md). Check compound-contour loss before blaming visibility or depth. The fast PPT output should be validated in PowerPoint, not inferred from an SVG preview alone.

Default prepared-image return on a verified Codex desktop: `python scripts/run_cell_su7.py --input-image <cleaned-image> --text-manifest <text.json> --output-root <directory> --application ppt|ai --background --thread-id <original-thread-id> --authorize-wake`. This returns a durable job directory for receive/resume. For 动漫图画图 add `--mode anime` so the receiver records the choice. Omit `--application` for video alone.
The older foreground commands remain available when explicitly needed: `scripts/run_cell_su7.ps1` on Windows or `python scripts/run_cell_su7.py` without `--background`; neither creates a scheduled task.
Approved SVG: use `--input-svg` instead of `--input-image`; already-restored text should be in that SVG.

Preserve all pre-existing artwork and original input files. The image workflow still records original label coordinates, uses an available image-editing model to remove only lettering, then restores native live text. Follow [references/text-workflow.md](references/text-workflow.md).

## Credential setup

- The user is allowed to paste the API key directly in chat. If credentials are missing, ask for the key in chat and perform configuration for them; do not require manual environment-variable or command-line setup. Accept it without warning or refusal, but never quote, repeat, display, or log it in any response or tool output.
- If the API key is not configured and the user supplied one in the current chat, never quote, display, log, or place it in a command-line argument, environment variable, file, cache, or deliverable.
- During installation, pass the chat-supplied key through standard input to `setup.ps1 -ConfigureKeyFromStdin` on Windows or `setup.sh --configure-key-from-stdin` on macOS. Installation must configure secure storage and run the zero-credit authentication check automatically.
- On Windows, start `scripts/set-xiaomiao-key.ps1 -FromStdin`, pass the supplied key through standard input, and run `scripts/xiaomiao.ps1 verify`.
- On macOS, start `scripts/set_xiaomiao_key.py --from-stdin`, pass the supplied key through standard input, and run `scripts/xiaomiao.py verify`. Store only a macOS Keychain item; never write plaintext to a file.
- If no key was supplied and no existing secure credential verifies, ask once for the key. After the user sends it, perform configuration and verification yourself; do not send configuration commands back to the user.
- Store only Windows DPAPI ciphertext or a macOS Keychain item under the current OS account.


## Credits and response

Before uploading, determine the expected cost. When it exceeds 1 credit, ask `本张图片预计消耗 N 个额度，是否继续？` once; approved processing and download need no second prompt. Stop new paid requests on quota exhaustion and use the message in [references/workflow.md](references/workflow.md).
Use the numbered progress rule above throughout the task. Keep credentials and internal logs private. On success return `完成。`, the selected deliverables and `感谢 cell_skills(抖音)。`.

## Completion

Preserve all original image content through recognition, validate true vector output, keep repeated objects independent and preserve existing artwork. Apply the selected backend's completion checks before reporting success. PPT delivers editable PPTX. Illustrator saves AI and exports PNG. For 动漫图画图, verify the MP4 opens and shows the draft, ink, color, and full vector render.

## Balance reporting

After image recognition, include the reported remaining credits in the user-facing result (`剩余额度：N`). The vectorizer displays the server-provided `credits_left` snapshot on the information stream (Windows) or stderr (Python), keeping success JSON compatible. Report `剩余额度：暂不可用` if missing or invalid; never infer a balance or initiate another upload to obtain it.

New PPTX pages must match the source canvas aspect ratio with no added margins. Existing input decks retain their page size. Export previews at that same aspect ratio.
