"""Resolve local SVG gradient stops and geometry for both native drawing backends."""

import math
import re

from fontTools.misc.transform import Transform
from fontTools.pens.boundsPen import BoundsPen
from fontTools.svgLib.path import parse_path

TAGS = {"linearGradient", "radialGradient"}
ID = r"[\w.:-]+"
LINK = re.compile(r"""url\(\s*(['"]?)#(""" + ID + r""")\1\s*\)""", re.I)
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"


def safe_link(tag, attr, value):
    """Only permit same-document paint references, including inline styles."""
    if attr.endswith("href") and value:
        return tag in TAGS and attr == "href" and re.fullmatch("#" + ID, value)
    if not re.search(r"url\s*\(", value, re.I):
        return True
    if attr == "style":
        for item in value.split(";"):
            if re.search(r"url\s*\(", item, re.I):
                key, _, raw = item.partition(":")
                if key.strip().lower() not in ("fill", "stroke") or not LINK.fullmatch(raw.strip()):
                    return False
        return True
    return attr in ("fill", "stroke") and LINK.fullmatch(value.strip())


def number(raw, scale=1.0):
    value = str(raw).strip()
    result = float(value[:-1]) * scale / 100 if value.endswith("%") else float(value.removesuffix("px"))
    if not math.isfinite(result):
        raise ValueError("Invalid SVG gradient coordinate")
    return result


def fraction(raw):
    return min(1., max(0., number(raw)))


class GradientTable:
    def __init__(self, root, canvas, color, style, transform):
        self.canvas, self.color, self.style, self.transform = canvas, color, style, transform
        self.definitions = {}
        self.resolved = {}
        for node in root.iter():
            if node.tag.rsplit("}", 1)[-1] in TAGS and node.get("id"):
                if node.get("id") in self.definitions:
                    raise ValueError("Duplicate SVG gradient id")
                self.definitions[node.get("id")] = node

    def definition(self, name, chain=()):
        if name in self.resolved:
            return self.resolved[name]
        if name not in self.definitions or name in chain or len(chain) >= 64:
            raise ValueError("Missing or cyclic local SVG gradient: " + name)
        node = self.definitions[name]
        parent = node.get("href") or node.get(XLINK_HREF)
        attrs, inherited = self.definition(parent[1:], (*chain, name)) if parent else ({}, [])
        attrs = {**attrs, **node.attrib}
        stops = []
        for stop in node:
            if stop.tag.rsplit("}", 1)[-1] != "stop":
                continue
            props = {**stop.attrib, **self.style(stop.get("style"))}
            color, alpha = self.color(props.get("stop-color", "black"), props.get("color", attrs.get("color", "black")))
            offset = max(stops[-1]["offset"] if stops else 0, fraction(props.get("offset", "0")))
            stops.append({"offset": offset, "color": color or [0, 0, 0],
                          "alpha": alpha * fraction(props.get("stop-opacity", "1"))})
        stops = stops or inherited
        if not stops or attrs.get("spreadMethod", "pad") != "pad":
            raise ValueError("Native drawing requires a gradient with stops and pad spread")
        if len(stops) == 1:
            stops = [dict(stops[0], offset=x) for x in (0., 1.)]
        self.resolved[name] = attrs, stops
        return attrs, stops

    def paints(self, presentation, path, transform):
        paints = {}
        bounds = None
        for role in ("fill", "stroke"):
            link = LINK.fullmatch(presentation.get(role, "").strip())
            if not link:
                continue
            name = link.group(2)
            attrs, stops = self.definition(name)
            units = attrs.get("gradientUnits", "objectBoundingBox")
            matrix = transform
            if units == "objectBoundingBox":
                if bounds is None:
                    pen = BoundsPen(None)
                    parse_path(path, pen)
                    bounds = pen.bounds
                if not bounds:
                    raise ValueError("Empty SVG gradient bounds")
                x, y, right, bottom = bounds
                if x == right or y == bottom:
                    raise ValueError("Degenerate SVG gradient bounds")
                matrix = matrix.translate(x, y).scale(right - x, bottom - y)
                width = height = 1.
            elif units == "userSpaceOnUse":
                width, height = self.canvas[2:]
            else:
                raise ValueError("Invalid SVG gradientUnits")
            matrix = matrix.transform(self.transform(attrs.get("gradientTransform")))
            if self.definitions[name].tag.rsplit("}", 1)[-1] == "linearGradient":
                x = number(attrs.get("x1", "0%"), width)
                y = number(attrs.get("y1", "0%"), height)
                dx = number(attrs.get("x2", "100%"), width) - x
                dy = number(attrs.get("y2", "0%"), height) - y
                # Map the gradient's normal by the inverse transpose, including nonuniform scaling.
                inv = matrix.inverse()
                nx, ny = dx * inv.xx + dy * inv.xy, dx * inv.yx + dy * inv.yy
                if nx == ny == 0:
                    raise ValueError("Zero-length SVG gradient axis")
                extent = (dx * dx + dy * dy) / (nx * nx + ny * ny)
                axis = [nx * extent, ny * extent]
                geometry = dict(kind="linear", origin=list(matrix.transformPoint((x, y))), axis=axis)
            else:
                x = number(attrs.get("cx", "50%"), width)
                y = number(attrs.get("cy", "50%"), height)
                radius = number(attrs.get("r", "50%"), math.hypot(width, height) / math.sqrt(2))
                if (radius <= 0 or number(attrs.get("fr", 0)) or
                        number(attrs.get("fx", x), width) != x or number(attrs.get("fy", y), height) != y):
                    raise ValueError("Native drawing requires a concentric radial gradient")
                geometry = dict(kind="radial", origin=list(matrix.transformPoint((x, y))),
                                axis=[radius * matrix.xx, radius * matrix.xy],
                                cross=[radius * matrix.yx, radius * matrix.yy])
            paints[role] = dict(geometry, stops=stops)
        return paints
