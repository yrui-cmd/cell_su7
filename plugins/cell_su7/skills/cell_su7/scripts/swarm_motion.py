"""Timing and geometry for the temporary SU7 cursor layer. Positions are slide points."""
import math

COLORS = [
    "1267FF", "FA315C", "5846EE", "00B697", "FF8510", "A13EEC",
    "02B153", "00ACEF", "EF21AC", "00ACB3", "207CEE", "8446E8",
]
FRAMES_PER_SECOND = 60
LABEL_LIMIT = 3


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def ease(value):
    p = clamp(value)
    return p * p * (3 - 2 * p)


def flight(start, end, index, amount, width, height, *, opening=False):
    """A quadratic bow with fixed endpoints. Compress the bow at slide edges."""
    if amount <= 0:
        return start
    if amount >= 1:
        return end
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    phase = ease(amount) * .72 + amount * .28
    peak = 4 * phase * (1 - phase)
    sign = 1 if index % 2 else -1
    curvature = sign * min((.19 + .045 * (index % 4)), .22 * height / max(length, 1))
    bow_x, bow_y = -dy * curvature, dx * curvature
    if opening:
        # Fan neighboring workers out even if several shapes share one starting point.
        angle = math.tau * index / len(COLORS) - math.pi / 2
        bow_x += math.cos(angle) * width * .16
        bow_y += math.sin(angle) * height * .23

    def component(base, delta, extent):
        room = extent - base if delta >= 0 else base
        if room <= 0:
            return base
        return base + room * math.tanh(peak * delta / room)

    return (component(start[0] + dx * phase, bow_x, width),
            component(start[1] + dy * phase, bow_y, height))


def leaders(parts, text_ids):
    """Choose stable identities, preferring the workers that type on a sparse slide."""
    active = [i for i, part in enumerate(parts) if part]
    active.sort(key=lambda i: (not any(s in text_ids for s in parts[i]), i))
    return active[:LABEL_LIMIT]


def frame_budget(count):
    """Bound work per object on dense vectors. Never skip a native reveal."""
    per_worker = max(1, math.ceil(count / len(COLORS)))
    if per_worker <= 5:
        return 25, 39
    if per_worker <= 20:
        return 12, 21
    if per_worker <= 70:
        return 5, 12
    return max(1, 240 // per_worker), 8
