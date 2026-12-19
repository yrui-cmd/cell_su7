"""Temporary SU7 pointers. Publish one live surface and one visibility batch per tick."""
import math
import os
import tempfile
import time
from collections import deque
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageFont

from swarm_motion import LABEL_LIMIT, clamp


class CursorOverlay:
    TRAIL_SECONDS = .265
    ARROW = ((0, 0), (7, 28), (12, 20), (20, 31), (26, 26), (18, 17), (28, 14))
    HINT_SIZE = (88, 22)

    def __init__(self, slide, width, height, colors, *, trace_mode=False):
        self.width, self.height = width, height
        self.palette = [tuple(bytes.fromhex(color)) for color in colors]
        self.scale = min(2, 1440 / width, 1080 / height)
        self.trace_mode = trace_mode
        self.image = Image.new('RGBA', (max(1, round(width * self.scale)), max(1, round(height * self.scale))))
        self.unit = clamp(min(self.image.width / 1360, self.image.height / 780), .78, 1.12)
        self.directory = tempfile.TemporaryDirectory(prefix='cell-ppt-cursors-')
        self.frame = 0
        self.pending_visibility = {}
        self.last_snapshot = None
        self.last_time = time.perf_counter()
        self.histories = [deque(maxlen=22) for _ in colors]
        self.trace_paths = [()] * len(colors)
        self.pointers = [SimpleNamespace(Left=0, Top=0, Visible=0) for _ in colors]
        self.boxes = [SimpleNamespace(Left=0, Top=0, Width=1, Height=1, Visible=0) for _ in colors]
        self.bubbles = [SimpleNamespace(Left=0, Top=0, Visible=0,
            TextFrame=SimpleNamespace(TextRange=SimpleNamespace(Text=''))) for _ in colors]
        self.pulses = {}
        self.tools = {}
        self.thumbnails = {}
        self.arriving = False
        self.surface = None
        self.pulse_count = self.fallbacks = 0
        fonts = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
        font_path = fonts / 'arialbd.ttf'
        self.font = (ImageFont.truetype(str(font_path), round(13 * self.unit))
                     if font_path.exists() else ImageFont.load_default())
        self.label_font = (ImageFont.truetype(str(font_path), round(39 * self.unit))
                           if font_path.exists() else ImageFont.load_default())
        self.style(list(range(min(LABEL_LIMIT, len(colors)))))
        self.shape = slide.Shapes.AddShape(1, 0, 0, width, height)
        self.shape.Name = 'SwarmCursorOverlay'
        self.shape.Line.Visible = 0
        self.shape.Visible = 0
        self.set_picture = self.shape.Fill.UserPicture
        self.shape_range = slide.Shapes.Range

    def style(self, primary):
        # The first three colors follow the same three lead workers for the whole page.
        order = list(primary[:LABEL_LIMIT])
        order += [i for i in range(len(self.palette)) if i not in order]
        self.colors = list(self.palette)
        self.badges = {}
        for n, index in enumerate(order):
            self.colors[index] = self.palette[n]
            if n < min(LABEL_LIMIT, len(primary)):
                self.badges[index] = self.badge_sprite(f'AI {n+1:02d}', self.colors[index])
        self.arrows = [self.arrow_sprites(color) for color in self.colors]

    def attach(self, owner, window):
        self.detach()
        try:
            from desktop_cursor_surface import DesktopSurface
            self.surface = DesktopSurface(owner, window, self.width, self.height)
            self.shape.Visible = 0
        except Exception as error:
            self.disable_surface(error)

    def detach(self):
        if self.surface is not None:
            self.surface.close()
            self.surface = None
        self.last_snapshot = None
        self.pulses.clear()
        for history in self.histories:
            history.clear()

    def disable_surface(self, error):
        self.detach()
        self.fallbacks += 1
        print("ELEMENT_PLAYBACK_PICTURE_FALLBACK|" + type(error).__name__, flush=True)

    def show(self, name, visible=True):
        self.pending_visibility[name] = visible

    def click(self, index, *, reset=False):
        pointer = self.pointers[index]
        if reset:
            self.histories[index].clear()
        self.pulses[index] = (pointer.Left, pointer.Top, None)
        self.pulse_count += 1

    def project(self, x, y):
        return round(x * self.scale), round(y * self.scale)

    def arrow_sprites(self, color):
        scale = 3 * self.unit
        sprite = Image.new('RGBA', (round(34 * scale), round(37 * scale)))
        draw = ImageDraw.Draw(sprite)
        draw.polygon([((x+3.2)*scale, (y+4)*scale) for x, y in self.ARROW], fill=(15, 36, 71, 76))
        points = [((x+1.6)*scale, (y+1.6)*scale) for x, y in self.ARROW]
        draw.line(points+[points[0]], fill='white', width=max(1, round(3*scale)), joint='curve')
        draw.polygon(points, fill=color+(255,))
        result = []
        for press in (1, .83):
            a = sprite.resize((round(34*self.unit*press), round(37*self.unit*press)),
                              Image.Resampling.LANCZOS)
            result.append((a, a.transpose(Image.Transpose.FLIP_LEFT_RIGHT),
                           a.transpose(Image.Transpose.FLIP_TOP_BOTTOM),
                           a.transpose(Image.Transpose.ROTATE_180)))
        return result

    def badge_sprite(self, text, color):
        width, height = round(61*self.unit), round(25*self.unit)
        sprite = Image.new('RGBA', (width * 3, height * 3))
        draw = ImageDraw.Draw(sprite)
        draw.rounded_rectangle((1, 1, sprite.width-2, sprite.height-2), radius=15,
                               fill=color+(255,), outline='white', width=3)
        left, top, right, bottom = draw.textbbox((0, 0), text, font=self.label_font)
        draw.text(((sprite.width - (right-left)) / 2 - left, (sprite.height - (bottom-top)) / 2 - top),
                  text, font=self.label_font, fill='white')
        return sprite.resize((width, height), Image.Resampling.LANCZOS)

    def draw_selection(self, draw, bounds, color):
        left, top = self.project(*bounds[:2])
        right, bottom = self.project(*bounds[2:])
        if right <= left or bottom <= top:
            return
        if not self.trace_mode:
            for x in range(0, self.image.width, 12):
                draw.line((x, bottom, x+6, bottom), fill=color+(86,))
            for y in range(0, self.image.height, 12):
                draw.line((right, y, right, y+6), fill=color+(86,))
        draw.rectangle((left, top, right, bottom), fill=color+(10,), outline=color+(185,))
        handles = [(left, top), (left, bottom), (right, top), (right, bottom)]
        if right-left > 95 and bottom-top > 55:
            handles += [((right+left)//2, y) for y in (top, bottom)]
            handles += [(x, (bottom+top)//2) for x in (left, right)]
        for x, y in handles:
            draw.rectangle((x-3, y-3, x+3, y+3), fill='white', outline=color+(242,))

    def pointer_visual(self, index, now):
        pointer, history = self.pointers[index], self.histories[index]
        if not pointer.Visible:
            history.clear()
            self.pulses.pop(index, None)
            return None, ()
        x, y = pointer.Left, pointer.Top
        if not (0 <= x <= self.width and 0 <= y <= self.height):
            history.clear()
            return None, ()
        point = self.project(x, y)
        if not (0 <= point[0] <= self.image.width and 0 <= point[1] <= self.image.height):
            history.clear()
            return None, ()
        point = min(point[0], self.image.width-1), min(point[1], self.image.height-1)
        while history and now-history[0][0] > self.TRAIL_SECONDS:
            history.popleft()
        if self.trace_mode and history and self.last_snapshot and self.trace_paths[index]:
            # Include intermediate corners between two display samples. A straight
            # chord through a sharp turn would draw outside the native outline.
            previous = self.last_snapshot[index][4]
            current = self.trace_paths[index]
            if not previous or len(previous) != len(current):
                history.clear()
            else:
                start = max(0, len(previous[-1]) - 1, len(current[-1]) - history.maxlen)
                for vertex in current[-1][start:-1]:
                    if history[-1][1] != vertex:
                        history.append((now, vertex))
        if not history or history[-1][1] != (x, y):
            history.append((now, (x, y)))
        else:
            history[-1] = (now, (x, y))
        segments, end, length = [], point, 0.
        for timestamp, xy in reversed(history):
            start = self.project(*xy)
            distance = math.dist(start, end)
            if not distance:
                continue
            # A slide switch or a collapsed batch must never leave a line across the slide.
            if distance > .36 * max(self.image.size):
                break
            length += distance
            fade = (1 - (now - timestamp) / self.TRAIL_SECONDS) * clamp((516-length)/145)
            if fade <= 0:
                break
            segments.append((start, end, round(218*fade)))
            end = start
        return point, tuple(reversed(segments))

    def draw_badge(self, index, x, y, occupied):
        badge = self.badges[index]
        w, h = badge.size
        candidates = [(x+20, y+31), (x+29, y-h+4), (x-w-11, y+18),
                      (x-w-11, y-h-6), (x+17, y+51)]
        if x+w+20 >= self.image.width and y+h+31 >= self.image.height:
            candidates.insert(0, (x-w-11, y-h-8))

        def cost(pos):
            l, t = pos
            if l < 0 or t < 0 or l+w >= self.image.width or t+h >= self.image.height:
                return 1000
            return sum(1 for a, b, c, d in occupied
                       if l < c+3 and t < d+3 and l+w > a-3 and t+h > b-3)
        l, t = min(candidates, key=cost)
        l = max(0, min(l, self.image.width-w))
        t = max(0, min(t, self.image.height-h))
        occupied.append((l, t, l+w, t+h))
        self.image.alpha_composite(badge, (l, t))

    def draw_arrow(self, index, point, pressed):
        x, y = point
        choices = self.arrows[index][int(pressed)]
        flip_x = x + choices[0].width > self.image.width
        flip_y = y + choices[0].height > self.image.height
        sprite = choices[int(flip_x)+2*int(flip_y)]
        margin = round(1.6*self.unit)
        x -= sprite.width-1-margin if flip_x else margin
        y -= sprite.height-1-margin if flip_y else margin
        self.image.alpha_composite(sprite, (x, y))

    def draw_tools(self, draw):
        for index, (x, y, kind) in self.tools.items():
            x, y = self.project(x, y)
            c = self.colors[index] if index in self.pulses else (56, 80, 111)
            draw.rounded_rectangle((x-17, y-16, x+17, y+16), radius=5, fill=(255, 255, 255, 248),
                                   outline=c+(130,))
            if kind == 'text':
                draw.line((x-7, y-7, x+7, y-7), c, width=3)
                draw.line((x, y-7, x, y+7), c, width=3)
                draw.line((x-4, y+7, x+4, y+7), c, width=2)
            elif kind == 'line':
                draw.line((x-8, y+7, x+7, y-7), c, width=2)
                draw.line((x, y-7, x+7, y-7, x+7, y), c, width=2)
            elif kind == 'box':
                draw.rectangle((x-8, y-6, x+8, y+6), fill=c+(21,), outline=c, width=2)
            else:
                draw.ellipse((x-7, y-7, x+7, y+7), fill=c+(25,), outline=c, width=2)

    def snapshot(self, now):
        result = []
        for index, (box, bubble) in enumerate(zip(self.boxes, self.bubbles)):
            point, trail = self.pointer_visual(index, now)
            selection = hint = pulse = None
            if point is not None:
                if box.Visible:
                    selection = box.Left, box.Top, box.Left + box.Width, box.Top + box.Height
                if bubble.Visible:
                    hint = (bubble.Left, bubble.Top, bubble.TextFrame.TextRange.Text)
                if index in self.pulses:
                    x, y, stamp = self.pulses[index]
                    if stamp is None:
                        self.pulses[index] = (x, y, now)
                        stamp = now
                    age = (now-stamp) / .295
                    if age < 1:
                        pulse = (self.project(x, y), age)
                    else:
                        del self.pulses[index]
            result.append((point, trail, selection, hint, self.trace_paths[index], pulse))
        return result

    def paint(self, snapshot):
        self.image.paste((0, 0, 0, 0), (0, 0, *self.image.size))
        draw = ImageDraw.Draw(self.image)
        occupied = []
        for i, (point, _, selection, _, _, _) in enumerate(snapshot):
            if not point or not selection:
                continue
            key = getattr(self.boxes[i], 'thumbnail', None)
            if key in self.thumbnails:
                x, y = self.project(*selection[:2])
                right, bottom = self.project(*selection[2:])
                w, h = right - x, bottom - y
                if 2 < w <= self.image.width * 2 and 2 < h <= self.image.height * 2:
                    picture = self.thumbnails[key].resize((w, h), Image.Resampling.BILINEAR)
                    self.image.alpha_composite(picture, (x, y))
        if self.tools:
            self.draw_tools(draw)
        for index, (point, trail, selection, hint, outline, pulse) in enumerate(snapshot):
            color = self.colors[index]
            if selection:
                self.draw_selection(draw, selection, color)
            for contour in outline:
                uv = [self.project(*v) for v in contour]
                if len(uv) > 1:
                    draw.line(uv, fill=color+(229,), width=max(2, round(self.unit*2.3)), joint='curve')
                elif uv:
                    draw.point(uv[0], fill=color+(245,))
            for start, end, opacity in trail:
                draw.line((start, end), fill=color+(opacity,), width=1+round(opacity/84))
            if pulse:
                (x, y), age = pulse
                r = (1-(1-age)**3) * self.unit * 24 + 3
                for radius, alpha, stroke in ((r, 247, 2), (r*1.3, 145, 1)):
                    draw.ellipse((x-radius, y-radius, x+radius, y+radius),
                                 outline=color+(round(alpha*(1-age)**1.7),), width=stroke)
            if point:
                x, y = point
                occupied.append((x-2, y-2, x+25, y+30))
            if hint:
                x, y = self.project(*hint[:2])
                caption = hint[2]
                w = round(draw.textlength(caption, font=self.font)) + 14
                x, y = max(0, min(self.image.width-w, x)), max(0, min(self.image.height-22, y))
                draw.rounded_rectangle((x, y, x+w, y+21), radius=5, fill='white', outline=color+(232,))
                draw.text((x+7, y+10), caption, font=self.font, fill=color, anchor='lm')
                occupied.append((x, y, x+w, y+21))
        if not self.arriving:
            for i in self.badges:
                if snapshot[i][0] is not None:
                    self.draw_badge(i, *snapshot[i][0], occupied)
        for i in reversed(range(len(snapshot))):
            point, pulse = snapshot[i][0], snapshot[i][-1]
            if point is not None:
                self.draw_arrow(i, point, bool(pulse and pulse[1] < .25))

    def publish(self, pacer=None):
        for visible in (False, True):
            names = tuple(name for name, value in self.pending_visibility.items() if value == visible)
            if names:
                self.shape_range(names).Visible = -1 if visible else 0
        self.pending_visibility.clear()
        now = time.perf_counter()
        snapshot = self.snapshot(now)
        self.last_time = now
        if snapshot == self.last_snapshot and not self.tools:
            return
        self.paint(snapshot)
        points = [item[0] for item in snapshot]
        if pacer is not None:
            pacer.before_display(points)
        if self.surface is not None:
            try:
                self.surface.present(self.image)
            except Exception as error:
                self.disable_surface(error)
                snapshot = self.snapshot(now)
                self.paint(snapshot)
        if self.surface is None:
            path = Path(self.directory.name) / f'frame-{self.frame:06d}.png'
            self.image.save(path, compress_level=1)
            self.set_picture(str(path))
            if self.frame == 0 or not self.shape.Visible:
                self.shape.Visible = -1
            # UserPicture has imported the previous bitmap. Bound disk use on long contours.
            if self.frame >= 2:
                (path.parent / f'frame-{self.frame-2:06d}.png').unlink(missing_ok=True)
        if pacer is not None:
            pacer.displayed(points)
        self.last_snapshot = snapshot
        self.frame += 1

    def close(self):
        self.detach()
        self.directory.cleanup()
