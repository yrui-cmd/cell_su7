# 0.4.18 — concise progress updates

- Show one short, numbered action per stage. Keep polling and technical details out of routine chat updates.
- Resume at the current stage after recognition. Preserve cost confirmations, error handling and delivery checks.

# 0.4.17 — fixed-view multi-cursor playback

- Keep the canvas fixed while PowerPoint and Illustrator draw. Show up to 12 color-coded pointers with fading trails, press rings and three lead labels.
- Animate PowerPoint drag handles, alignment guides and straight connectors. Stream pointer frames in memory on supported Windows desktops.
- Start detailed tracing on the contour, preserve the speed ceiling and clear trails between contours. Remove temporary artwork on completion or cancellation.
- Keep the recognition pipeline and anime presentation mode unchanged.

# 0.4.16 — live drawing after recognition

- Carry the selected presentation and speed through verified result return and text restoration.
- Resume interrupted drawing from the same receipt and avoid duplicate playback on repeated acknowledgements.
- Preserve common linear and radial fills and stop opacity in native drawing.

# 0.4.15 — Xiaomiao recognition

- Use the documented Xiaomiao image submission and SVG result routes.
- Require a verified Xiaomiao result for bitmap tracing. Allow local touch-ups on a copy of the returned artwork.
- Keep existing SVG editing and replay available.

# 0.4.14 — recognition and recovery

- Keep standard recognition as the default across all three presentation types.
- Require explicit approval and a live balance check for optional higher-cost recognition.
- Save the request identifier before upload and validate the returned SVG before resuming the original job.

# 0.4.13 — anime drawing presentation

- Add 动漫图画图 as the third presentation type, with a pale draft, progressive inking, regional color, and a hold on the finished vector render.
- Carry the presentation choice through Xiaomiao receipt and text restoration. Render an MP4 from the validated Master SVG and optionally build the selected editable format.

# 0.4.12 — Illustrator detailed tracing

- Add a selectable native Illustrator playback mode with up to 12 contour-following pointers and a 3 cm/s ceiling per pointer.
- Preserve original paint order, compound holes and live text as each native object completes.
- Carry the choice through SVG, image and background-receipt entrypoints. Keep the selected speed available on the original job.
- Validate Illustrator 2026 on Windows and exercise the macOS bridge with mocks.

# 0.4.11 — speed-limited detailed tracing

- Cap each detailed-tracing cursor at 3 cm/s in the fitted PowerPoint preview.
- Calibrate using the current Windows display and PowerPoint zoom, with a nominal fallback when physical dimensions are unavailable.
- Hide the cursor while transferring between disconnected contours, and keep the already traced lines visible.
- Support a lower per-cursor limit through the PowerShell launcher and Python CLI.

# 0.4.10 — selectable PowerPoint tracing

- Add 快速描摹 (quick tracing, `-Mode Drag`) and 细节描摹 (detailed tracing, `-Mode Trace`) as selectable display modes.
- Trace native lines and curves at the pointer tip. Reveal each finished editable graphic after its contour is drawn.
- Restore the full-screen slide layout on return to the playback window.

- Split the source path/object sequence into 12 contiguous segments, advance all pointers together, expand graphic frames and reveal live text character by character.
- Hide each pointer as its own segment finishes. Share one temporary cursor layer, batch native reveals and cache glyph operations before playing.
- Prepare the full-screen editor and request foreground activation before drawing. Pause on focus loss, support a run-specific start gate, and refit after setup.
- Preserve the complete native deck, source geometry, compound holes and text; remove preview helpers from saved output.
- Add offline playback regression checks and package/runtime dependencies. Desktop playback remains Windows-only; no paid image request was used for validation.

# 0.4.9 — Python receipt and same-chat continuation

- Add a detached per-job Python receiver and a scoped live desktop bridge. No automations, heartbeat, cron or scheduled tasks.
- Persist the original image ID, validate the downloaded vector SVG, and wake the originating chat once before native drawing.
- Fence ambiguous upload/wake acknowledgements against duplicate sends or charges; preserve stop/resume and text manifests.
- Eight offline receiver tests and a read-only Windows desktop connection probe passed. No paid recognition or real wake message was used for testing; macOS wake remains unverified.

# 0.4.8 — direct recognition without resolution enhancement

- Remove the cell_high_solution prerequisite and invocation from both branches.
- When cell_no_ai is approved, wait for its result, verify it, and use it directly for recognition. When declined, use the verified cleaned image directly.
- Keep text manifests, source coordinates, image validation, editable output and existing billing checks.
- Fix release cleanup filtering on Windows PowerShell so source files remain in the ZIP; check required staged files before compression.
- Update Chinese/English documentation and the package checks. No paid image task was submitted to validate this release.

# 0.4.7 — faithful enhancement for both watermark branches

- Require cell_high_solution faithful enhancement before path recognition whether cell_no_ai is accepted or declined.
- Keep the no branch free of cell_no_ai charges while prohibiting direct recognition of the unenhanced cleaned image.
- Preserve the original text manifest and source canvas across both enhancement routes.

# 0.4.6 — faithful enhancement after cell_no_ai

- Require the downloaded cell_no_ai result to pass through the separately installed cell_high_solution faithful route before path recognition.
- Preserve the original text manifest and source canvas while validating enhanced-image alignment.
- Add a codeload fallback when Git cannot synchronize the latest cell_no_ai main branch.

# 0.4.5 — automatic cell_no_ai synchronization

- Check and synchronize cell_no_ai at installation and before each new skill task.
- Back up replaced files and preserve credentials and unrelated configuration.
- Include the opening SynthID and subsequent tracing notice.

# 0.4.4 — receive results and standalone cell_no_ai

- Require waiting for and downloading watermark results before completion.
- Introduce both functions for each user invocation; deliver received images directly.
- Publish cell_no_ai independently at https://github.com/yrui-cmd/cell_no_ai.

# 0.4.3 — bundled watermark dependency and balance preflight

- Install cell_no_ai alongside cell_su7; preserve existing standalone installations.
- Document GET /api/balance and require a valid available balance before submission.
- Introduce both watermark functions when starting a new request.

# 0.4.2 — optional pre-recognition cell_no_ai step

- Ask after text removal and before recognition upload; yes authorizes one extra-credit treatment, no continues directly.
- Wait for returned imagery, preserve text coordinates, and resume the same service job.
- cell_no_ai dependency is currently unavailable; the yes branch pauses rather than pretending to call it.

# 0.4.1 — individual-path playback

- Prefer zero-delay sequential native-path display on Windows PowerPoint.
- Prepare an isolated hidden copy and reveal objects in source order without clipboard transfers.
- Preserve compound holes and source canvas ratio; explicitly retain macOS file-only limits.

# 0.4.0 — compound holes, fast PPT and platform routing

- Preserve compound contours in native PPT; reject unsafe legacy COM splitting.
- Default PPT to atomic OOXML on both OSes; redraw Illustrator once per batch.
- Add macOS Illustrator AppleScript bridge, resumable batch reconciliation and explicit validation status.
- Validate the real 2,614-object example in Windows PowerPoint; Mac desktop tests remain outstanding.

# Latest — back-to-front playback

- Explicitly require bottommost-first playback within and across batches.
- Keep the first adjacent opaque duplicate instead of deleting earlier backgrounds; preserve cross-layer repetitions and transparency that affect compositing.
- Clarify SVG cache order versus imported Illustrator collection order and add multi-batch background regression coverage.

# Editable text restoration

- Restore text recording, model-assisted removal of lettering, and native editable text reinsertion; no specific image model is required.
- Save original canvas dimensions, label coordinates, bounds and baseline metadata in a per-job manifest; map source pixels to the vector canvas.
- Correct PowerPoint text anchoring and rotation, and shared-pivot multiline SVG rotation. Add text-restoration and coordinate regression tests.
- Retain remaining-credit reporting and both drawing backends in the standalone cell_su7 repository.

# 0.3.0 — cell_su7

- Unify both distributions under cell_su7 with user-selected PPT / Illustrator drawing.
- Send original images directly to path recognition; remove text cleanup and reinsertion.
- Preserve backend-specific rendering, cache schemas, ordering and post-processing.

# Changelog

## 0.2.0 - Unreleased

- Use one reconstruction, text, SVG parsing, culling, cache, batching, and native-object contract on Windows and macOS.
- Keep live PowerPoint COM drawing on Windows and add native editable OOXML output for saved PPTX files on macOS.
- Add macOS Keychain credential storage, cross-platform installation, and diagnostics.
- Move stable runtime values into `platform-contract.json`; remove frozen manifests and fixed-tag installation requirements.
- Allow a user-supplied chat API key to be configured automatically through stdin without echoing it.
- Add install-time OS, Python, PowerPoint/WPS, credential, and backend matching with a non-secret runtime profile.
- Add automatic dependency installation and native editable OOXML fallback when live presentation automation is unavailable.

## 0.1.1 - 2026-08-27

- Describe the product consistently as live PowerPoint drawing rather than path presentation.
- Rename drawing-cache state and runtime contract fields while preserving bottom-to-top editable drawing behavior.
- Align the GitHub homepage with the established stable-plugin documentation structure.

## 0.1.0 - 2026-08-27

- Freeze the tested cell_su7 PowerPoint drawing workflow.
- Add live editable text, native freeform paths, single-cache drawing, hidden-path culling, and existing-slide protection.
- Add locked dependencies, DPAPI credential storage, package tests, PowerPoint end-to-end tests, release ZIP, and SHA256 verification.
