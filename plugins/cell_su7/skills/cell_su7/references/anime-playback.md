# 动漫图画图

The third SU7 presentation type turns a completed vector result into a drawing-process video. The canvas starts white, pale pink and blue guide strokes appear, the contours ink in, color regions fill, and the full Master SVG stays on screen at the end. An MP4 of 18 seconds at 30 fps is the default. The video uses the Master SVG aspect ratio, with a 1440-pixel long edge.

## Select the third type after recognition

Use the regular SU7 image preparation and Xiaomiao path recognition for a new raster input. For a desktop background job, add `--mode anime` to the normal image submission so the receiver retains the presentation choice. Once the receipt and SVG hash are verified, restore any original text and validate the Master SVG. Use that Master for the video. For an already recognized job, use its saved Master SVG or restore its text from the verified receipt. Resuming or rendering another video uses the same returned SVG.

```bash
python scripts/run_cell_su7.py --input-svg master.svg --output-root output --mode anime
```

The output is `output/shibielujingN/shibielujingN-anime.mp4`. An optional `--application ppt` or `--application ai` also builds the corresponding editable file from the same Master. The MP4 stays a canvas-only presentation for either backend. Provide a different duration or explicit filename at display time with the renderer.

```bash
python scripts/render_anime_playback.py --input-svg master.svg --output-video drawing.mp4 --duration 23
```

## Local runtime and verification

Put FFmpeg with the libx264 encoder on PATH. From the `cell_su7` skill directory, install the optional video dependencies into the Python used for display. On Windows with the Python Launcher, use `py -3` in place of `python` to select that runtime.

```bash
python -m pip install -r requirements-anime.txt
```

The renderer samples visible contours and color regions from the recognized artwork and restores the full vector render for the closing hold. Live text uses the fonts available to the renderer. Check the opening, the inking stage, the color stage, and the settled last frame against the Master SVG. For a playback failure, keep the Master and rerun the display command.
