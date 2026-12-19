# Four platform combinations

Windows native reconstruction playback additionally requires `pypinyin` and `pywin32`, alongside `python-pptx` and Pillow, in the Python selected by the launcher (`py -3` when available, otherwise `python`). Check these imports before a live run and install missing packages into that runtime. File-only OOXML output does not require the Windows playback packages.

| Platform / application | Runtime | Validation status |
|---|---|---|
| Windows PowerPoint | Native OOXML file generation; optional simple-path COM | Complex 2,614-object sample opened and visually checked in PowerPoint; white compound holes preserved |
| macOS PowerPoint | Same native OOXML file generation; open saved PPTX | Shared file/structure tests; actual Mac PowerPoint not tested here |
| Windows Illustrator | Native COM, selectable batch drawing and speed-limited tracing | Native compound paths and editable text verified in Illustrator 2026. New fixed-view cursor effects tested with a mock document |
| macOS Illustrator | `osascript` Apple Events with the shared Illustrator runtime | Batch and tracing routes covered by bridge mocks. Mac desktop validation remains pending |

## Commands

`python scripts/run_cell_su7.py --input-image cleaned.png --text-manifest text.json --output-root output --application ppt`

Change `ppt` to `ai` for Illustrator. For approved vector input use `--input-svg master.svg` without `--text-manifest`.

For the third presentation type, use `--input-svg master.svg --mode anime` after Xiaomiao recognition, text restoration and SVG validation. The [anime drawing renderer](anime-playback.md) writes a local MP4. The editable backend remains selectable through `--application`.

Illustrator must already be running with the target document open. Windows uses `Illustrator.Application.30`; macOS resolves the installed app by bundle id `com.adobe.illustrator`. macOS may require Automation permission for the launching host to control Illustrator. A denied or unavailable bridge is an explicit failure, not permission to launch another app or silently fall back to raster artwork.

PowerPoint file generation does not need PowerPoint running. To append to a saved deck, the lower-level PPT backend accepts `--input-pptx` and `--slide-index`; save to a new output path. The Windows legacy COM path remains available explicitly for simple non-compound illustrations. WPS is experimental and is not the default.

## Geometry and speed

Keep compound contours together, source order unchanged, and native editable text. Prepare PPT once and use an isolated editor copy for playback. Illustrator uses 20–50-object batches with more frequent redraws during live sessions. Do not use a white-cover workaround or split a failed compound into filled child shapes. The cached SVG routes preserve common local linear and concentric radial gradients with individual stop opacity. PowerPoint approximates radial extents using its native circle gradient. Inspect the actual result. Complex paint servers, arbitrary masks, non-canvas clips and even-odd PPT fills may require preprocessing on an approved copy or explicit rejection.

AppleScript uses Illustrator's `do javascript` command on a JSX file. Reference: [Adobe-hosted scripting example](https://community.adobe.com/questions-652/how-to-pass-arguments-from-applescript-to-javascript-jsx-illustrator-extendscript-809731). Runtime availability must still be checked on the destination Mac.
