#!/usr/bin/env python3
"""Night Manager -- one 1024x1024 PNG, drawn with the standard library only.

A small orange cat runs a convenience store alone at 3 a.m.: uniform vest,
name tag, one paw on the barcode scanner, scanning a can of fish for
itself while the till, snack shelves and drinks fridge glow around it.

Rendering: the scene is rasterised at 2x with hand-written primitives
(rectangles, ellipses, polygons, thick lines, a tiny 5x7 bitmap font),
box-downsampled for smooth edges, and encoded as a PNG with zlib+struct.
No external assets, no network, fully deterministic.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor while drawing


# --------------------------------------------------------------------------
# Tiny 5x7 bitmap font (only the glyphs the picture needs)
# --------------------------------------------------------------------------
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["###..", "#..#.", "#...#", "#...#", "#...#", "#..#.", "###.."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "0": [".###.", "#..##", "#.#.#", "##..#", "#...#", "#...#", ".###."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    ":": [".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    " ": ["....."] * 7,
}


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """RGB raster at SS x SIZE, addressed in final-image coordinates."""

    def __init__(self):
        self.w = SIZE * SS
        self.h = SIZE * SS
        self.px = bytearray(self.w * self.h * 3)

    # -- low level ---------------------------------------------------------
    def _span(self, y, x0, x1, color):
        """Fill one supersampled row segment [x0, x1)."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w, x1)
        if x1 <= x0:
            return
        i = (y * self.w + x0) * 3
        self.px[i:i + (x1 - x0) * 3] = bytes(color) * (x1 - x0)

    # -- primitives (coordinates in final-image space) ---------------------
    def rect(self, x, y, w, h, color):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS), int((y + h) * SS)
        for yy in range(y0, y1):
            self._span(yy, x0, x1, color)

    def vgrad(self, x, y, w, h, top, bottom):
        for i in range(int(h)):
            self.rect(x, y + i, w, 1, mix(top, bottom, i / max(1, h - 1)))

    def ellipse(self, cx, cy, rx, ry, color):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            fy = (yy / SS - cy) / ry
            if abs(fy) > 1:
                continue
            dx = rx * math.sqrt(1 - fy * fy)
            self._span(yy, int((cx - dx) * SS), int((cx + dx) * SS), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def rrect(self, x, y, w, h, r, color):
        r = min(r, w / 2, h / 2)
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    def polygon(self, pts, color):
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
        n = len(pts)
        for yy in range(y0, y1 + 1):
            fy = yy / SS
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= fy < y2p) or (y2p <= fy < y1p):
                    xs.append(x1 + (fy - y1p) * (x2 - x1) / (y2p - y1p))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, int(xs[i] * SS), int(xs[i + 1] * SS), color)

    def line(self, x1, y1, x2, y2, width, color):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
        self.circle(x1, y1, width / 2, color)
        self.circle(x2, y2, width / 2, color)

    def polyline(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, steps=40):
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
                cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.polyline(pts, width, color)

    def text(self, cx, y, s, scale, color, bold=False):
        """Bitmap text centred on cx, top at y. scale = px per font pixel."""
        total = len(s) * 6 * scale - scale
        x = cx - total / 2
        for ch in s.upper():
            glyph = FONT.get(ch, FONT[" "])
            for row in range(7):
                for col in range(5):
                    if glyph[row][col] == "#":
                        self.rect(x + col * scale, y + row * scale,
                                  scale, scale, color)
                        if bold:
                            self.rect(x + col * scale + scale * 0.45,
                                      y + row * scale, scale, scale, color)
            x += 6 * scale
        return total

    # -- output ------------------------------------------------------------
    def downsample(self):
        """Box-filter SS x SS blocks down to SIZE x SIZE RGB rows."""
        src, w = self.px, self.w
        rows = []
        for y in range(SIZE):
            row = bytearray(SIZE * 3)
            base0 = (y * SS) * w * 3
            base1 = (y * SS + 1) * w * 3
            for x in range(SIZE):
                i0 = base0 + x * SS * 3
                i1 = base1 + x * SS * 3
                o = x * 3
                for c in range(3):
                    row[o + c] = (src[i0 + c] + src[i0 + 3 + c] +
                                  src[i1 + c] + src[i1 + 3 + c]) // 4
            rows.append(bytes(row))
        return rows


def write_png(path, rows):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + r for r in rows)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# --------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------
WALL_TOP, WALL_BOT = (18, 74, 84), (10, 46, 58)
CREAM = (255, 243, 214)
ORANGE = (244, 145, 52)
ORANGE_D = (214, 105, 30)
ORANGE_L = (255, 190, 110)
PINK = (255, 120, 150)
NAVY = (30, 52, 96)
TEAL = (16, 140, 140)
TEAL_D = (10, 96, 104)
RED = (232, 60, 60)
DARK = (38, 30, 34)
WHITE = (255, 255, 255)


# --------------------------------------------------------------------------
# Scene pieces
# --------------------------------------------------------------------------
def draw_window(c):
    """Night window behind the cat, neon OPEN sign, moon and stars."""
    c.rrect(330, 92, 364, 300, 18, (8, 30, 44))
    c.rrect(344, 106, 336, 272, 12, (13, 34, 74))
    # distant rooftops
    c.polygon([(344, 378), (344, 318), (420, 318), (420, 292), (486, 292),
               (486, 330), (560, 330), (560, 300), (626, 300), (626, 378)],
              (9, 22, 52))
    for wx, wy in ((372, 336), (448, 310), (520, 348), (592, 320), (404, 356)):
        c.rect(wx, wy, 12, 16, (255, 214, 120))
    # moon + stars
    c.circle(614, 158, 30, (255, 240, 190))
    c.circle(600, 148, 26, (13, 34, 74))
    for sx, sy in ((386, 140), (440, 182), (512, 132), (560, 196),
                   (402, 226), (650, 232), (478, 238)):
        c.circle(sx, sy, 3.5, (220, 235, 255))
        c.line(sx - 8, sy, sx + 8, sy, 2.5, (170, 205, 255))
        c.line(sx, sy - 8, sx, sy + 8, 2.5, (170, 205, 255))
    # window frame cross
    c.rect(506, 106, 12, 272, (8, 30, 44))
    c.rect(344, 234, 336, 12, (8, 30, 44))
    # neon OPEN sign hanging in the window
    c.line(430, 106, 452, 140, 3, (90, 110, 130))
    c.line(594, 106, 572, 140, 3, (90, 110, 130))
    c.rrect(424, 140, 176, 66, 30, (30, 16, 52))
    c.rrect(430, 146, 164, 54, 26, (52, 22, 78))
    c.text(512, 156, "OPEN", 5, (255, 110, 180), bold=True)
    c.text(512, 156, "OPEN", 5, (255, 190, 225))


def draw_clock(c):
    """Wall clock, hands at 3:00 sharp."""
    c.circle(512, 62, 44, (8, 34, 44))
    c.circle(512, 62, 38, CREAM)
    for k in range(12):
        a = k * math.pi / 6
        r1 = 30 if k % 3 == 0 else 33
        c.line(512 + r1 * math.sin(a), 62 - r1 * math.cos(a),
               512 + 36 * math.sin(a), 62 - 36 * math.cos(a),
               4 if k % 3 == 0 else 2.5, DARK)
    c.line(512, 62, 512, 36, 6, DARK)          # minute hand up
    c.line(512, 62, 534, 62, 7, RED)           # hour hand on 3
    c.circle(512, 62, 5, DARK)


def snack_packet(c, x, y, w, h, color, accent):
    c.rrect(x, y, w, h, 6, color)
    c.rect(x, y + 5, w, 5, mix(color, WHITE, 0.35))
    c.rect(x, y + h - 10, w, 5, mix(color, DARK, 0.18))
    c.ellipse(x + w / 2, y + h * 0.44, w * 0.34, h * 0.19, accent)
    c.rect(x + 5, y + h * 0.44 - 3, w - 10, 6, mix(color, DARK, 0.22))
    c.circle(x + w / 2, y + h * 0.44, 6, mix(color, WHITE, 0.35))
    c.circle(x + w / 2, y + h * 0.44, 3, accent)
    for i in range(3):                       # tiny label lines
        c.rect(x + 9, y + h - 26 + i * 6, w - 18 - i * 7, 3,
               mix(color, WHITE, 0.55))


def draw_snack_shelves(c):
    """Left-hand shelves stacked with colourful snack packets and cans."""
    c.rrect(28, 150, 272, 522, 14, (8, 40, 52))
    c.rrect(40, 162, 248, 498, 10, (22, 92, 104))
    c.rrect(66, 176, 196, 44, 10, (255, 196, 64))
    c.text(164, 186, "SNACKS", 4, (120, 60, 10), bold=True)
    palette = [(232, 60, 60), (255, 170, 40), (70, 190, 90), (70, 130, 230),
               (170, 90, 220), (255, 110, 170), (40, 200, 200), (250, 220, 80)]
    accents = [CREAM, WHITE, (255, 240, 170), CREAM]
    seed = 7
    for shelf in range(4):
        top = 238 + shelf * 108
        for i in range(4):
            seed = (seed * 37 + 11) % 997
            col = palette[seed % len(palette)]
            acc = accents[seed % len(accents)]
            x = 52 + i * 60
            if shelf == 2:      # a row of cans
                c.rrect(x + 6, top + 14, 42, 66, 7, col)
                c.ellipse(x + 27, top + 16, 21, 7, (210, 220, 228))
                c.rect(x + 6, top + 42, 42, 16, acc)
                c.circle(x + 27, top + 50, 6, col)
            else:
                snack_packet(c, x, top, 52, 82, col, acc)
        c.rect(40, top + 84, 248, 10, (8, 40, 52))
        c.rect(40, top + 84, 248, 3, (120, 200, 205))
    # SALE starburst stuck on the shelf corner
    star = []
    for k in range(24):
        a = k * math.pi / 12
        r = 46 if k % 2 == 0 else 34
        star.append((282 + r * math.cos(a), 262 + r * math.sin(a)))
    c.polygon(star, RED)
    c.text(282, 252, "SALE", 2.6, WHITE, bold=True)


def bottle(c, x, y, w, h, color):
    c.rrect(x, y + h * 0.22, w, h * 0.78, 7, color)
    c.polygon([(x + 3, y + h * 0.26), (x + w / 2 - 6, y + 6),
               (x + w / 2 + 6, y + 6), (x + w - 3, y + h * 0.26)], color)
    c.rect(x + w / 2 - 7, y, 14, 9, (240, 240, 240))
    c.rect(x + 4, y + h * 0.48, w - 8, h * 0.24, CREAM)
    c.rect(x + 6, y + h * 0.30, 5, h * 0.6, mix(color, WHITE, 0.45))


def draw_fridge(c):
    """Right-hand drinks fridge with a cold cyan glow."""
    c.rrect(724, 150, 272, 522, 14, (8, 40, 52))
    c.rrect(736, 162, 248, 498, 10, (170, 232, 245))
    c.vgrad(736, 162, 248, 498, (205, 244, 252), (140, 214, 238))
    c.rrect(762, 176, 196, 44, 10, TEAL)
    c.text(860, 186, "DRINKS", 4, WHITE, bold=True)
    palette = [(240, 90, 60), (255, 180, 40), (80, 200, 110), (60, 150, 240),
               (255, 110, 170), (120, 90, 230)]
    seed = 13
    for shelf in range(4):
        top = 238 + shelf * 108
        for i in range(5):
            seed = (seed * 41 + 7) % 997
            col = palette[seed % len(palette)]
            x = 748 + i * 47
            if shelf % 2 == 0:
                bottle(c, x, top, 36, 84, col)
            else:
                c.rrect(x + 2, top + 10, 34, 72, 6, col)
                c.ellipse(x + 19, top + 12, 17, 6, (220, 230, 238))
                c.rect(x + 2, top + 38, 34, 18, CREAM)
                c.rect(x + 7, top + 16, 5, 60, mix(col, WHITE, 0.5))
        c.rect(736, top + 86, 248, 8, (110, 180, 205))
    # glass shine (two thin diagonal streaks) + door split
    c.polygon([(818, 232), (846, 232), (776, 660), (752, 660)],
              (222, 248, 255))
    c.polygon([(874, 232), (886, 232), (816, 660), (806, 660)],
              (210, 242, 252))
    c.rect(854, 162, 8, 498, (90, 160, 190))
    c.rrect(838, 400, 8, 90, 4, (70, 130, 160))
    c.rrect(874, 400, 8, 90, 4, (70, 130, 160))


def draw_cat_body(c):
    """Torso in uniform vest (lower half later hidden by the counter)."""
    # tail curling up in an S on the cat's left, striped, pointed tip
    c.polyline([(398, 726), (352, 672), (338, 600), (352, 536), (378, 500)],
               26, ORANGE)
    c.polygon([(364, 522), (392, 488), (392, 528)], ORANGE)
    c.line(340, 588, 362, 580, 12, ORANGE_D)
    c.line(346, 640, 368, 632, 12, ORANGE_D)
    c.line(358, 528, 380, 516, 12, ORANGE_D)
    # body / shirt
    c.ellipse(512, 668, 138, 128, CREAM)
    # navy vest panels
    c.polygon([(408, 566), (478, 600), (478, 760), (392, 760), (392, 640)],
              NAVY)
    c.polygon([(616, 566), (546, 600), (546, 760), (632, 760), (632, 640)],
              NAVY)
    c.ellipse(408, 640, 34, 96, NAVY)
    c.ellipse(616, 640, 34, 96, NAVY)
    # vest buttons + pocket
    for by in (640, 676, 712):
        c.circle(486, by, 6, (255, 205, 90))
        c.circle(538, by, 6, (255, 205, 90))
    c.rrect(416, 688, 44, 34, 5, mix(NAVY, WHITE, 0.18))
    # red bow tie at the throat
    c.polygon([(512, 596), (472, 578), (472, 614)], RED)
    c.polygon([(512, 596), (552, 578), (552, 614)], RED)
    c.circle(512, 596, 11, (190, 40, 40))
    # name tag: the one concrete comic detail, big and readable,
    # pinned on the chest where neither arm crosses it
    c.rrect(396, 618, 92, 54, 8, (210, 220, 228))
    c.rrect(398, 616, 92, 54, 8, WHITE)
    c.rect(398, 616, 92, 13, TEAL)
    c.text(444, 638, "MISO", 3.3, NAVY, bold=True)
    c.circle(412, 622, 4, WHITE)


def draw_cat_head(c):
    cx, cy = 512, 452
    # ears
    c.polygon([(cx - 128, cy - 62), (cx - 142, cy - 168), (cx - 52, cy - 118)],
              ORANGE)
    c.polygon([(cx + 128, cy - 62), (cx + 142, cy - 168), (cx + 52, cy - 118)],
              ORANGE)
    c.polygon([(cx - 116, cy - 84), (cx - 124, cy - 146), (cx - 70, cy - 112)],
              PINK)
    c.polygon([(cx + 116, cy - 84), (cx + 124, cy - 146), (cx + 70, cy - 112)],
              PINK)
    # head
    c.ellipse(cx, cy, 152, 132, ORANGE)
    c.ellipse(cx, cy + 52, 104, 78, ORANGE_L)          # muzzle area
    c.ellipse(cx - 96, cy + 34, 42, 30, (255, 170, 120))  # cheeks
    c.ellipse(cx + 96, cy + 34, 42, 30, (255, 170, 120))
    # tabby stripes on the forehead and cheeks
    for dx, ln in ((-52, 44), (0, 56), (52, 44)):
        c.line(cx + dx, cy - 126, cx + dx * 0.8, cy - 126 + ln, 13, ORANGE_D)
    for s in (-1, 1):
        c.line(cx + s * 138, cy - 6, cx + s * 104, cy + 4, 11, ORANGE_D)
        c.line(cx + s * 134, cy + 34, cx + s * 104, cy + 38, 11, ORANGE_D)
    # little work cap, tilted, between the ears
    c.ellipse(cx - 6, cy - 118, 86, 40, TEAL)
    c.polygon([(cx - 92, cy - 112), (cx + 80, cy - 112),
               (cx + 96, cy - 92), (cx - 108, cy - 92)], TEAL_D)
    c.circle(cx - 6, cy - 148, 12, (255, 205, 90))
    c.circle(cx - 6, cy - 104, 13, CREAM)              # cap badge
    c.circle(cx - 6, cy - 104, 6, ORANGE)
    # sleepy half-closed eyes with heavy lids and eye-bags
    for s in (-1, 1):
        ex = cx + s * 62
        c.ellipse(ex, cy - 6, 27, 24, WHITE)
        c.ellipse(ex, cy + 2, 15, 17, (70, 44, 30))
        c.circle(ex - 5, cy - 4, 5, WHITE)
        c.ellipse(ex, cy - 20, 30, 16, ORANGE)         # drooping lid
        c.arc(ex, cy - 8, 29, 22, math.pi * 1.08, math.pi * 1.92, 6, DARK)
        c.arc(ex, cy + 16, 24, 13, math.pi * 0.15, math.pi * 0.85, 5,
              ORANGE_D)                                # eye-bag
        # raised, unimpressed brow
        c.line(ex - 26, cy - 48, ex + 26, cy - 42, 7, ORANGE_D)
    # nose, tiny yawn, whiskers
    c.polygon([(cx - 13, cy + 38), (cx + 13, cy + 38), (cx, cy + 54)], PINK)
    c.ellipse(cx, cy + 84, 17, 21, (120, 50, 60))      # yawn
    c.ellipse(cx, cy + 94, 11, 10, PINK)
    c.arc(cx, cy + 84, 18, 22, 0, math.pi * 2, 4, ORANGE_D)
    for s in (-1, 1):
        for dy, tilt in ((-6, -14), (12, 0), (30, 14)):
            c.line(cx + s * 58, cy + 46 + dy, cx + s * 168,
                   cy + 40 + dy + tilt, 4, (255, 250, 240))


def draw_counter(c):
    # counter top (slight perspective) then the front face
    c.polygon([(0, 726), (1024, 726), (1024, 786), (0, 786)], (240, 222, 190))
    c.polygon([(0, 726), (1024, 726), (1024, 740), (0, 740)], (255, 244, 214))
    c.rect(0, 786, 1024, 238, TEAL_D)
    c.rect(0, 786, 1024, 16, TEAL)
    for i in range(4):                                  # front panels
        x = 36 + i * 252
        c.rrect(x, 826, 216, 160, 14, mix(TEAL_D, WHITE, 0.10))
        c.rrect(x + 12, 838, 192, 136, 10, mix(TEAL_D, (0, 0, 0), 0.12))
    # left poster: fresh fish
    c.rrect(52, 840, 184, 132, 10, CREAM)
    c.ellipse(128, 892, 52, 26, (70, 160, 220))
    c.polygon([(174, 892), (206, 868), (206, 916)], (70, 160, 220))
    c.circle(102, 884, 6, WHITE)
    c.circle(102, 884, 3, DARK)
    c.arc(128, 892, 30, 18, -0.9, 0.9, 5, (40, 110, 180))
    c.text(144, 934, "FRESH!", 3.4, (16, 96, 140), bold=True)
    # right poster: open all night
    c.rrect(788, 840, 184, 132, 10, (20, 34, 84))
    c.circle(880, 888, 30, (255, 240, 190))
    c.circle(866, 878, 25, (20, 34, 84))
    for sx, sy in ((820, 864), (928, 902), (842, 916)):
        c.circle(sx, sy, 3.5, (220, 235, 255))
    c.text(880, 934, "ALL NIGHT", 2.9, (255, 220, 130), bold=True)
    # paw-print decals on the middle panels
    for px, py in ((396, 946), (628, 946)):
        c.ellipse(px, py, 20, 15, mix(TEAL_D, WHITE, 0.22))
        for dx, dy in ((-24, -16), (-8, -24), (8, -24), (24, -16)):
            c.ellipse(px + dx, py + dy, 7, 9, mix(TEAL_D, WHITE, 0.22))
    c.rrect(342, 838, 340, 72, 14, (255, 196, 64))      # front sign
    c.rrect(342, 838, 340, 14, 7, (255, 220, 130))
    c.text(512, 858, "24H MART", 5.2, (110, 56, 8), bold=True)
    # conveyor belt strip on the left of the top
    c.rrect(24, 736, 300, 42, 10, (70, 78, 92))
    for i in range(7):
        c.rect(44 + i * 42, 740, 8, 34, (96, 106, 122))


def draw_till(c):
    """Checkout till on the cat's right (viewer's left)."""
    # receipt curling out of the side of the till
    c.polygon([(292, 646), (340, 646), (352, 572), (336, 552), (310, 566),
               (288, 554)], WHITE)
    for i in range(4):
        c.rect(300, 574 + i * 16, 34 - (i % 2) * 9, 5, (170, 180, 190))
    # body + keypad
    c.rrect(96, 640, 230, 104, 14, (52, 62, 84))
    c.rrect(96, 640, 230, 26, 12, (74, 88, 112))
    for r in range(3):
        for col in range(5):
            c.rrect(116 + col * 40, 678 + r * 20, 30, 14, 4,
                    (200, 214, 228) if (r + col) % 3 else (255, 205, 90))
    # screen on a stand, showing the fish total
    c.rect(196, 596, 22, 52, (52, 62, 84))
    c.rrect(104, 500, 212, 104, 12, (38, 46, 66))
    c.rrect(116, 512, 188, 80, 8, (150, 240, 205))
    c.text(224, 524, "FISH", 4, (16, 84, 64), bold=True)
    c.text(210, 556, "3.00", 4.4, (16, 84, 64), bold=True)
    # little fish icon on the screen
    c.ellipse(142, 538, 15, 8, (16, 120, 96))
    c.polygon([(155, 538), (166, 529), (166, 547)], (16, 120, 96))
    c.circle(136, 536, 2.5, WHITE)


def draw_scanner_and_goods(c):
    """Scanner with the cat's dinner on it, plus a few groceries."""
    # paper grocery bag with a fish tail sticking out of the top
    c.polygon([(854, 648), (844, 602), (872, 624), (900, 602), (890, 648)],
              (90, 170, 230))
    c.polygon([(822, 660), (922, 660), (912, 748), (832, 748)], (216, 168, 104))
    c.rect(822, 660, 100, 16, (190, 142, 82))
    c.ellipse(872, 714, 15, 11, (160, 112, 62))
    for dx, dy in ((-18, -12), (-6, -18), (6, -18), (18, -12)):
        c.ellipse(872 + dx, 714 + dy, 5, 7, (160, 112, 62))
    # milk carton
    c.polygon([(932, 662), (990, 662), (990, 748), (932, 748)], WHITE)
    c.polygon([(932, 662), (961, 634), (990, 662)], (120, 190, 240))
    c.rect(932, 692, 58, 30, (120, 190, 240))
    c.text(961, 700, "MILK", 1.9, WHITE, bold=True)
    # scanner base with glowing red glass
    c.rrect(620, 700, 190, 48, 12, (52, 62, 84))
    c.rrect(636, 692, 158, 26, 10, (120, 30, 40))
    c.rrect(644, 696, 142, 18, 8, (255, 80, 80))
    # the can of fish being scanned (big, label facing the viewer)
    c.rrect(672, 624, 88, 76, 10, (90, 170, 230))
    c.ellipse(716, 626, 44, 12, (215, 228, 238))
    c.ellipse(716, 626, 30, 8, (170, 192, 208))
    c.rect(672, 652, 88, 28, CREAM)
    c.ellipse(708, 666, 19, 9, (40, 110, 180))
    c.polygon([(726, 666), (742, 656), (742, 676)], (40, 110, 180))
    c.circle(700, 663, 3, WHITE)
    c.circle(700, 663, 1.6, DARK)
    # red scan beams fanning over the can
    for tx in (680, 716, 752):
        c.line(716, 706, tx, 632, 4, (255, 60, 60))
    c.circle(716, 706, 7, (255, 120, 120))


def draw_paws(c):
    """Arms over the counter: one paw flat, one working the scanner."""
    # left paw (viewer's left) resting flat, clear of the name tag
    c.polyline([(416, 692), (394, 722), (398, 740)], 54, ORANGE)
    c.ellipse(398, 746, 44, 23, ORANGE)
    for dx in (-20, 0, 20):
        c.line(398 + dx, 732, 398 + dx, 754, 5, ORANGE_D)
    c.ellipse(398, 752, 15, 9, PINK)
    # right arm reaching to the scanner, paw pressing the fish can down
    c.polyline([(602, 654), (650, 614), (708, 618)], 52, ORANGE)
    for x, y in ((632, 628), (672, 614)):               # arm stripes
        c.line(x, y - 24, x + 8, y + 22, 10, ORANGE_D)
    c.ellipse(714, 618, 42, 25, ORANGE)
    for dx in (-22, 0, 22):                             # toes over the rim
        c.ellipse(714 + dx, 636, 10, 12, ORANGE)
        c.line(714 + dx, 622, 714 + dx, 640, 5, ORANGE_D)


def render():
    c = Canvas()
    # wall + ceiling lights
    c.vgrad(0, 0, SIZE, SIZE, WALL_TOP, WALL_BOT)
    for wy in range(120, 726, 76):              # subtle wall tile lines
        c.rect(0, wy, SIZE, 3, mix(WALL_TOP, WHITE, 0.07))
    for wx in range(64, SIZE, 128):
        c.rect(wx, 0, 3, 726, mix(WALL_TOP, WHITE, 0.05))
    for lx in (164, 512, 860):
        c.ellipse(lx, 44, 150, 34, mix(WALL_TOP, (255, 244, 200), 0.30))
        c.rrect(lx - 110, 26, 220, 26, 13, (255, 248, 220))
        c.rrect(lx - 110, 26, 220, 10, 5, WHITE)
    draw_window(c)
    draw_snack_shelves(c)
    draw_fridge(c)
    draw_clock(c)
    draw_cat_body(c)
    draw_cat_head(c)
    draw_counter(c)
    draw_till(c)
    draw_scanner_and_goods(c)
    draw_paws(c)
    # floor shadow strip under the counter edge
    c.rect(0, 1006, SIZE, 18, (6, 34, 42))
    return c


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, render().downsample())
    print(f"wrote {path}: {SIZE}x{SIZE}, {size} bytes")


if __name__ == "__main__":
    main()
