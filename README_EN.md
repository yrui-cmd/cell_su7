# cell_su7

Rebuild one scientific image as editable paths and live text in **PowerPoint or Adobe Illustrator**.

`cell_su7` records every label and its source position, asks an available image-editing model to remove only the text, verifies the remaining graphics against the original, and sends the checked working image directly for path recognition. It then draws from background to foreground and restores the recorded labels as editable objects. The original image remains unchanged.

## What you get

- native editable PPTX, or editable AI plus a final PNG;
- a text manifest with source coordinates;
- preserved canvas ratio and source layer order;
- exact-path deduplication without flattening valid occlusion or compound holes;
- the balance snapshot returned by the recognition service.

This standalone repository contains both drawing backends. On Windows, run `setup.ps1`; on macOS, run `bash setup.sh`. Illustrator uses Windows COM or a macOS AppleScript bridge. The Mac bridge is implemented but has not yet been verified on a physical Mac desktop.

Use `scripts/run_cell_su7.ps1 -InputImage cleaned.png -TextManifest text.json -OutputRoot output -Application ppt` or `-Application ai`. On macOS use `scripts/run_from_image.py --input-image cleaned.png --text-manifest text.json --output-root output`.

PowerPoint retains exact-path deduplication, literal paint order, native editable objects, existing-artwork protection and OOXML output. Illustrator retains its cache, persistent connection, batching, resumable playback, periodic AI saving and final PNG export. The original secure credentials and credit gates remain in use.

PPT now defaults to fast native OOXML on both OSes, preserving compound holes. Illustrator refreshes per batch and never falls back to filled contour splitting. See the platform matrix in `references/backends.md` for validation limits.

## Choose a Windows PowerPoint playback mode

- **Quick tracing (快速描摹)** (`-Mode Drag`, default). Colored pointers fan out from the center, follow curved approaches and expand frames or draw straight connectors.
- **Detailed tracing (细节描摹)** (`-Mode Trace`). Pointers start on the native contours and the visible outline extends at each tip. Each pointer is capped at 3 cm/s in the current display. For a slower pace, pass `-MaxCursorCmPerSecond 2`.

After initial fitting the canvas stays fixed, including on resume. Short trails and click rings mark pointer motion. Only three lead pointers have labels. Choose a mode when asking Codex to replay an editable deck, or pass the flag to `run_ppt_path_playback.ps1`. Both modes advance 12 contiguous source-order slices in parallel, reveal editable text character by character, and hide each completed pointer. [Playback guide](plugins/cell_su7/skills/cell_su7/references/powerpoint-workflow.md)

## Illustrator playback

Keep the current zoom and center throughout playback. Select Quick tracing for a preview of up to 12 native objects at a time or Detailed tracing for up to 12 speed-limited contour pointers. Detailed tracing uses a 3 cm/s ceiling per cursor in the current Illustrator view. With an approved SVG, pass `--application ai --mode trace` to the selector. Use `--max-cursor-cm-per-second 2` for a lower limit. The new Illustrator cursor effects have been tested with a mock document. [Illustrator playback guide](plugins/cell_su7/skills/cell_su7/references/illustrator-workflow.md)

## Third presentation type — 动漫图画图

Choose Anime drawing to show a pale draft, progressive ink, regional color, and a finished-art hold in an 18-second MP4. For a new image, complete Xiaomiao recognition and validate the Master SVG with restored text before presenting. Add `--application ppt` or `--application ai` when editable output is also needed.

```bash
python plugins/cell_su7/skills/cell_su7/scripts/run_cell_su7.py --input-svg master.svg --output-root output --mode anime
```

[Anime drawing playback guide](plugins/cell_su7/skills/cell_su7/references/anime-playback.md)

Installation includes the required **cell_no_ai** dependency as a separate skill. Existing standalone installations are synchronized with the official main branch; changed files are backed up and credentials are preserved. For manual installation, copy both skill directories. Installing this dependency does not authorize paid processing: its live balance check and one-credit authorization remain required.

Since 0.4.8, the workflow has no resolution-enhancement step. If the user approves cell_no_ai, download and verify its result, then use that image directly for path recognition. If the user declines, use the verified cleaned image directly without calling or charging cell_no_ai. Validate unchanged aspect ratio, layout and alignment. Keep the original text manifest and `source_canvas` coordinate system so restored labels remain aligned.

## Python result return

Use the prepared-image selector with `--background --thread-id <original-chat> --authorize-wake`. A per-job Python process receives and validates the SVG before waking the same Codex desktop chat once. It creates no scheduled tasks and never repeats an ambiguous upload or wake request. The original chat restores live text and continues the selected drawing backend. See [Python return](plugins/cell_su7/skills/cell_su7/references/python-return.md). Windows desktop connectivity is checked; macOS wake is not yet desktop-validated.
