"""Prepare Illustrator's transient contour and display data from an existing cache."""

import argparse
import ctypes
import json
from pathlib import Path
import platform

from path_speed import windows_display_metrics
from path_trace import PathTrace, cubic_samples
from prepare_illustrator_cache import write_json_atomic


def sample_subpath(subpath):
    anchors = subpath["points"]
    if not anchors:
        return
    yield tuple(anchors[0]["a"])
    pairs = list(zip(anchors, anchors[1:]))
    if subpath["closed"]:
        pairs.append((anchors[-1], anchors[0]))
    for start, end in pairs:
        a, b, c, d = map(tuple, (start["a"], start["r"], end["l"], end["a"]))
        if a == b and c == d:
            yield d
        else:
            yield from cubic_samples(a, b, c, d)


def traced_outlines(atom):
    if atom["kind"] == "text":
        return []
    outlines = [list(sample_subpath(subpath)) for subpath in atom["subpaths"]]
    try:
        trace = PathTrace(outlines)
    except ValueError:
        return []
    return [{"points": points, "distances": distances}
            for points, distances in zip(trace.outlines, trace.distances)]


def windows_window_size(hwnd):
    caps, rectangle = windows_display_metrics(hwnd)
    width_mm, height_mm, width_px, height_px, dpi_x, dpi_y = caps
    left, top, right, bottom = rectangle
    if min(width_mm, height_mm, width_px, height_px) > 0:
        mm_per_pixel = max(width_mm / width_px, height_mm / height_px)
        basis = "windows-display"
    else:
        mm_per_pixel = 25.4 / (min(dpi_x, dpi_y) or 96)
        basis = "nominal-dpi"
    return {"widthMm": (right - left) * mm_per_pixel,
            "heightMm": (bottom - top) * mm_per_pixel, "basis": basis}


class Size(ctypes.Structure):
    _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]


def mac_display_size():
    core = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    list_displays = core.CGGetActiveDisplayList
    uint = ctypes.c_uint32
    list_displays.argtypes = (uint, ctypes.POINTER(uint), ctypes.POINTER(uint))
    list_displays.restype = ctypes.c_int
    count = uint()
    if list_displays(0, None, ctypes.byref(count)) or not count.value:
        raise RuntimeError("Cannot measure an active macOS display for Illustrator")
    displays = (uint * count.value)()
    if list_displays(len(displays), displays, ctypes.byref(count)):
        raise RuntimeError("Cannot list the active macOS displays for Illustrator")
    get_size = core.CGDisplayScreenSize
    get_size.argtypes = (uint,)
    get_size.restype = Size
    rotation = core.CGDisplayRotation
    rotation.argtypes = (uint,)
    rotation.restype = ctypes.c_double
    # The viewport cannot exceed the combined display dimensions, including
    # when an Illustrator window spans displays. Quartz can estimate missing EDID.
    widths, heights = [], []
    for display in displays[:count.value]:
        size = get_size(display)
        sideways = round(rotation(display) / 90) % 2
        widths.append(size.height if sideways else size.width)
        heights.append(size.width if sideways else size.height)
    if not widths or min(widths) <= 0 or min(heights) <= 0:
        raise RuntimeError("Invalid macOS display dimensions for Illustrator")
    return {"widthMm": sum(widths), "heightMm": sum(heights), "basis": "macos-display"}


def write_trace(cache, path, display):
    if display["widthMm"] <= 0 or display["heightMm"] <= 0:
        raise ValueError("Illustrator tracing requires a visible window with a display size")
    payload = {
        "sourceSha256": cache["source_sha256"],
        "display": display,
        "contours": [traced_outlines(atom) for atom in cache["atoms"]],
    }
    write_json_atomic(path, payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--window-handle", type=int)
    args = parser.parse_args()
    if platform.system() == "Windows":
        if not args.window_handle:
            parser.error("Windows requires --window-handle")
        display = windows_window_size(args.window_handle)
    elif platform.system() == "Darwin":
        display = mac_display_size()
    else:
        parser.error("Illustrator requires Windows or macOS")
    cache = json.loads(args.cache.read_text(encoding="utf-8-sig"))
    write_trace(cache, args.output, display)


if __name__ == "__main__":
    main()
