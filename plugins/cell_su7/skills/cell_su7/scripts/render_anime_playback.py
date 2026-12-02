#!/usr/bin/env python3
"""Render the third SU7 presentation type from a completed Master SVG."""

from __future__ import annotations

import argparse
from io import BytesIO
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from xml.etree import ElementTree as ET

from validate_vector_svg import audit_svg, local_name


FPS = 30
DEFAULT_DURATION = 18
LONG_EDGE = 1440
INK_END = .55
COLOR_START = .57
FINISHED = .91


def duration_seconds(value: str) -> int:
    seconds = int(value)
    if not 5 <= seconds <= 120:
        raise argparse.ArgumentTypeError("Duration must be between 5 and 120 seconds")
    return seconds


def render_svg(source: Path, view_box: list[float]):
    """Render the complete vector and its graphics-only version at the same scale."""
    import numpy as np
    from PIL import Image
    from resvg_py import svg_to_bytes

    _, _, width, height = view_box
    scale = LONG_EDGE / max(width, height)
    size = tuple(max(2, 2 * round(value * scale / 2)) for value in (width, height))
    tree = ET.parse(source)
    root = tree.getroot()
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    root.set("width", str(size[0]))
    root.set("height", str(size[1]))

    def pixels():
        data = svg_to_bytes(svg_string=ET.tostring(root, encoding="unicode"), background="#ffffff")
        image = Image.open(BytesIO(data)).convert("RGB")
        if image.size != size:
            raise ValueError("SVG render size differs from the Master SVG viewBox")
        return np.array(image)

    finished = pixels()
    removed = False
    for node in list(root.iter()):
        for child in list(node):
            if local_name(child.tag) == "text":
                node.remove(child)
                removed = True
    return pixels() if removed else finished, finished


def stroke_paths(skeleton):
    """Split the ink centerline at junctions, with one traversal per link."""
    import numpy as np

    pixels = {tuple(point) for point in np.argwhere(skeleton)}
    directions = ((-1, 0), (0, -1), (0, 1), (1, 0), (-1, -1), (-1, 1), (1, -1), (1, 1))
    links = {}
    for y, x in pixels:
        links[y, x] = [
            (y + dy, x + dx) for dy, dx in directions
            if (y + dy, x + dx) in pixels
            and not (dy and dx and ((y + dy, x) in pixels or (y, x + dx) in pixels))
        ]
    paths = []
    visited = set()
    for start in sorted(pixels, key=lambda point: (len(links[point]) == 2, point)):
        if not links[start]:
            paths.append(np.array([start], dtype=np.int32))
        for neighbor in links[start]:
            if (start, neighbor) in visited:
                continue
            points = [start]
            current, next_point = start, neighbor
            while True:
                visited.add((current, next_point))
                visited.add((next_point, current))
                points.append(next_point)
                continuation = [p for p in links[next_point] if (next_point, p) not in visited]
                if len(links[next_point]) != 2 or not continuation:
                    break
                current, next_point = next_point, continuation[0]
            paths.append(np.array(points, dtype=np.int32))
    return paths


def ordered_strokes(paths, height: int):
    import numpy as np

    def location(path):
        y, x = path.mean(axis=0)
        row = min(7, int(y * 8 / height))
        return row, x if row % 2 == 0 else -x, y

    last = np.array([0, 0])
    for path in sorted(paths, key=location):
        if np.linalg.norm(path[-1] - last) < np.linalg.norm(path[0] - last):
            path = path[::-1]
        yield path
        last = path[-1]


def path_times(shape, paths, start: float, end: float):
    import numpy as np

    seed = np.full(shape, np.inf, dtype=np.float32)
    lengths = [np.r_[0, np.hypot(*np.diff(path, axis=0).T).cumsum()] for path in paths]
    total = sum(length[-1] + 5 for length in lengths)
    passed = 0.0
    for path, length in zip(paths, lengths):
        y, x = path.T
        valid = (0 <= y) & (y < shape[0]) & (0 <= x) & (x < shape[1])
        timing = start + (end - start) * (passed + length[valid]) / total
        np.minimum.at(seed, (y[valid], x[valid]), timing)
        passed += length[-1] + 5
    return seed


def ink_and_sketch(graphics):
    import numpy as np
    from scipy import ndimage as ndi
    from skimage.feature import canny
    from skimage.morphology import skeletonize

    gray = graphics @ np.array([.299, .587, .114], dtype=np.float32)
    pen_width = max(7, 2 * round(max(gray.shape) / 144) + 1)
    local_paper = ndi.grey_closing(gray, size=(pen_width, pen_width))
    opacity = np.clip((local_paper - gray - 5) / 55, 0, 1) * np.clip((215 - gray) / 88, 0, 1)
    ink = opacity > .09
    labels, _ = ndi.label(ink, structure=np.ones((3, 3), dtype=bool))
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    ink = sizes[labels] >= 10
    if ink.sum() < max(16, gray.size // 1800):
        # Light or lineless art still has contours where adjacent visible colors meet.
        ink = canny(gray / 255, sigma=1.25, low_threshold=.055, high_threshold=.12)
        if not ink.any():
            for channel in graphics.transpose(2, 0, 1):
                ink |= canny(channel / 255, sigma=1.25, low_threshold=.055, high_threshold=.12)
        opacity = ndi.gaussian_filter(ink.astype(np.float32), .72) * 2.4
    else:
        opacity *= ndi.binary_dilation(ink)
    paths = stroke_paths(skeletonize(ink))
    if not paths:
        raise ValueError("No visible contours found in the Master SVG")
    paths = list(ordered_strokes(paths, gray.shape[0]))
    ink_seed = path_times(gray.shape, paths, .18, INK_END)
    near = ndi.distance_transform_edt(np.isinf(ink_seed), return_distances=False, return_indices=True)
    ink_time = ink_seed[tuple(near)]

    # Select long strokes throughout the image for a lighter, simpler draft.
    draft_paths = []
    for row in range(7):
        zone = [path for path in paths if min(6, int(path[:, 0].mean() * 7 / gray.shape[0])) == row]
        draft_paths.extend(sorted(zone, key=len, reverse=True)[:10])
    draft_paths = list(ordered_strokes(draft_paths, gray.shape[0]))
    offset = np.array([1, -1])
    draft_seed = path_times(gray.shape, [path + offset for path in draft_paths], .01, .235)
    if not np.isfinite(draft_seed).any():
        draft_seed = path_times(gray.shape, draft_paths, .01, .235)
    distance, near = ndi.distance_transform_edt(np.isinf(draft_seed), return_indices=True)
    draft_time = draft_seed[tuple(near)]
    draft_alpha = np.clip(1.95 - distance, 0, 1).astype(np.float32)
    return ink_time, opacity, draft_time, draft_alpha, len(paths)


def paint_regions(graphics):
    import numpy as np
    from PIL import Image, ImageFilter
    from scipy import ndimage as ndi

    height, width = graphics.shape[:2]
    sampled = Image.fromarray(graphics).filter(ImageFilter.GaussianBlur(1.1))
    colors = sampled.quantize(colors=18)
    palette = np.array(colors.getpalette(), dtype=np.float32).reshape(-1, 3)
    color_map = np.asarray(colors)
    regions = []
    for index in np.unique(color_map):
        labels, count = ndi.label(color_map == index)
        areas = np.bincount(labels.ravel(), minlength=count + 1)
        for identifier, bounds in enumerate(ndi.find_objects(labels), 1):
            if areas[identifier] < max(8, height * width // 26000):
                continue
            y, x = bounds
            area = int(areas[identifier])
            score = (y.start + y.stop) / (2 * height) + .15 * (x.start + x.stop) / (2 * width)
            score -= .16 * math.sqrt(area / (height * width))
            background = (area > height * width * .12 and
                          y.stop - y.start > height * .72 and x.stop - x.start > width * .76)
            local_mask = labels[bounds] == identifier
            regions.append((background, score, bounds, local_mask))
    if not regions:
        raise ValueError("No usable color regions found in the Master SVG")
    regions.sort(key=lambda region: region[:2])
    y, x = np.ogrid[:height, :width]
    starts = np.full((height, width), np.inf, dtype=np.float32)
    foreground = max(1, sum(not region[0] for region in regions))
    for index, (backdrop, _, bounds, mask) in enumerate(regions):
        rows, cols = bounds
        base = .824 if backdrop else COLOR_START + .235 * index / foreground
        cross = (y[rows] - rows.start) / max(1, rows.stop - rows.start)
        down = (x[:, cols] - cols.start) / max(1, cols.stop - cols.start)
        stagger = .029 * (.65 * cross + .35 * down)
        starts[bounds][mask] = (base + stagger)[mask]
    nearest = ndi.distance_transform_edt(np.isinf(starts), return_distances=False, return_indices=True)
    starts = starts[tuple(nearest)]
    flat = .78 * palette[color_map] + .22 * graphics.astype(np.float32)
    return starts, flat


def smooth_front(t: float, starts, width: float):
    import numpy as np

    fraction = np.clip((t - starts) / width, 0, 1)
    return fraction * fraction * (3 - 2 * fraction)


def animation_frames(graphics, finished, count: int):
    import numpy as np

    ink_time, ink_alpha, draft_time, draft_alpha, strokes = ink_and_sketch(graphics)
    paint_time, flat = paint_regions(graphics)
    final_graphics = graphics.astype(np.float32)
    text_mask = np.any(finished != graphics, axis=2)
    draft_color = np.array([200, 146, 184], dtype=np.float32)
    cool_color = np.array([142, 194, 203], dtype=np.float32)
    paper = np.full(graphics.shape, 255, dtype=np.float32)
    shift = np.linspace(0, 1, graphics.shape[0], dtype=np.float32)[:, None, None]
    pencil = draft_color + (cool_color - draft_color) * shift
    ink_color = np.array([76, 53, 90], dtype=np.float32)
    print(f"ANIME_RENDER|strokes={strokes}|frames={count}", flush=True)
    for frame in range(count):
        t = frame / (count - 1)
        if t >= FINISHED:
            yield finished
            continue
        image = paper.copy()
        if t < .52:
            fade = 1 - smooth_front(t, .255, .265)
            draft = draft_alpha * smooth_front(t, draft_time, .004) * (.68 * fade)
            image += (pencil - image) * draft[:, :, None]
        if COLOR_START <= t:
            base = smooth_front(t, paint_time, .031)
            details = smooth_front(t, paint_time + .026, .028)
            image += (flat - image) * base[:, :, None]
            image += (final_graphics - image) * details[:, :, None]
        else:
            details = 0
        if .18 <= t:
            line = ink_alpha * smooth_front(t, ink_time, .0032) * (1 - details)
            image += (ink_color - image) * line[:, :, None]
        if .85 <= t and text_mask.any():
            text = text_mask * smooth_front(t, .85, .05)
            image += (finished - image) * text[:, :, None]
        yield np.rint(np.clip(image, 0, 255)).astype(np.uint8)


def render_video(source: Path, output: Path, duration: int):
    report = audit_svg(source, strict_ids=False, allow_raster=False)
    if report["status"] != "PASS":
        raise ValueError("Master SVG validation failed: " + " ".join(report["errors"]))
    if output.suffix.lower() != ".mp4" or output.exists():
        raise ValueError("Choose a new .mp4 output filename")
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise ValueError("Anime drawing requires FFmpeg on PATH")
    graphics, finished = render_svg(source, report["view_box"])
    height, width = graphics.shape[:2]
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".anime-") as directory:
        temp = Path(directory) / "render.mp4"
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
            "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{width}x{height}",
            "-framerate", str(FPS), "-i", "pipe:0", "-an",
            "-vf", "scale=out_color_matrix=bt709",
            "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-movflags", "+faststart", str(temp),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            try:
                with encoder.stdin as feed:
                    for image in animation_frames(graphics, finished, duration * FPS):
                        feed.write(image.tobytes())
            except BrokenPipeError as error:
                raise ValueError(f"FFmpeg stopped with exit code {encoder.wait()}") from error
            if encoder.wait() or not temp.is_file() or not temp.stat().st_size:
                raise ValueError("FFmpeg did not produce a complete anime drawing video")
        # Reserve the destination at delivery so simultaneous renders cannot replace each other.
        with output.open("xb"):
            pass
        try:
            os.replace(temp, output)
        except OSError:
            output.unlink(missing_ok=True)
            raise
    return {"ok": True, "mode": "anime", "mp4": str(output.resolve()),
            "duration_seconds": duration, "fps": FPS, "width": width, "height": height}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-svg", required=True, type=Path, help="Completed and verified SU7 Master SVG")
    parser.add_argument("--output-video", required=True, type=Path)
    parser.add_argument("--duration", type=duration_seconds, default=DEFAULT_DURATION)
    args = parser.parse_args()
    try:
        result = render_video(args.input_svg, args.output_video, args.duration)
    except ImportError as error:
        parser.exit(1, f"Anime drawing dependencies unavailable ({error}). "
                       "Install requirements-anime.txt into this Python runtime.\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Anime drawing: {error}\n")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
