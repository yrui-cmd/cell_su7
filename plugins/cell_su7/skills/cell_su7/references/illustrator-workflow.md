# Illustrator post-processing

Windows uses COM and macOS uses `run_illustrator.py` / AppleScript with the same cached JSX. Use the shared cached Illustrator runtime: `run_cell_lct.ps1`, `prepare_illustrator_cache.py`, and `cell_lct_cached_runtime.jsx`.
Validate the API-returned SVG; preserve geometry, proportions and literal paint order. Parse the Master SVG once into `geometry-cache.json` and `playback.json`; reuse the immutable cache for every batch.
Keep ordinary consecutive batches at 20–50 atoms. A whole job smaller than 20 may use one batch; only genuinely complex atoms may be singletons. Rebalance a short final batch and retry unchanged batches.
Keep one Illustrator connection and the original target document throughout playback. Save periodically and at completion; export PNG once after all batches finish. Resume from the first incomplete batch without changing the target, placement or completed objects.

## Choose a drawing mode

- **快速描摹** (default) keeps the native batches of 20–50 atoms. Up to 12 colored pointers preview the next missing objects with curved travel and drag outlines. Commit in source order.
- **细节描摹** (`--mode trace` in Python, `-Mode Trace` in PowerShell) assigns up to 12 pointers to consecutive ranges of the entire source sequence. Each pointer appears on the native contour, draws to its tip, and hides during transfers. Finished shapes remain editable, including compound holes and live text.

Use `--max-cursor-cm-per-second 2` in Python or `-MaxCursorCmPerSecond 2` in PowerShell to lower the default 3 cm/s ceiling. The limit uses the current artboard view and a conservative estimate from the reported Illustrator window or display dimensions. The log records the scale basis and peak speed. Keep the zoom and view center fixed in both modes, including on resume. The shared cursor renderer uses a temporary native layer with fading trails, press rings and up to three lead labels. Remove the layer and restore the prior active layer on completion, interruption or error. The cursor renderer has mock document tests for both modes.

细节描摹 saves AI and PNG after the temporary preview layer is cleared. The launcher reports a run-specific `cancel_file`; to stop, create that file and wait for Illustrator to clean up the preview. Completed native artwork remains in the open document. Resume with the same mode, input, document, layer and job or work directory. The runtime reconciles completed objects before continuing.

## Illustrator behavior

- Draw into the document already open when playback begins.
- Append visible native paths and live text in exact Master SVG paint order.
- Preserve every existing object. Never delete, hide, replace, rename, move, or cover existing artwork.
- Do not hide, preload, reveal, or replace a completed result.
- Keep completed objects in place and resume from the first incomplete batch after interruption.
- 快速描摹 uses a zero inter-object delay by default. 细节描摹 advances by distance and elapsed display time.


## Completion

Check complete vector geometry, no raster wrapper, correct paint order and proportions, one cache parse, compliant batches, one connection, unchanged existing artwork, saved AI, one final PNG export and visual correctness in Illustrator. For the text-restoration workflow, confirm that every recorded label is live editable text with correct content and placement, and that no residual outlined lettering is duplicated beneath it.

Redraw while previewing each group of pointers. Keep the original batch boundaries for saving and recovery. Preserve compound holes even on error: if native compound construction fails, stop with the atom incomplete rather than splitting its contours into opaque shapes. macOS bridge implementation has mocked tests only; actual Mac desktop behavior remains to be validated.
