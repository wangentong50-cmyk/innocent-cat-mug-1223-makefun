#!/usr/bin/env python3
"""Original cartoon renderer: an innocent cat beside a fallen coffee mug.

Pure standard library. Draws at 2x and box-downsamples for smooth edges,
then writes a single 960x960 PNG.
"""
import math
import os
import struct
import zlib

SIZE = 960
SCALE = 2
W = SIZE * SCALE
H = SIZE * SCALE


def _clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def blend(self, x, y, color, alpha=1.0):
        if 0 <= x < W and 0 <= y < H:
            i = (y * W + x) * 3
            if alpha >= 1.0:
                self.px[i], self.px[i + 1], self.px[i + 2] = color
            else:
                keep = 1.0 - alpha
                self.px[i] = _clamp(self.px[i] * keep + color[0] * alpha)
                self.px[i + 1] = _clamp(self.px[i + 1] * keep + color[1] * alpha)
                self.px[i + 2] = _clamp(self.px[i + 2] * keep + color[2] * alpha)

    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        xa, xb = int(x0 * SCALE), int(x1 * SCALE)
        ya, yb = int(y0 * SCALE), int(y1 * SCALE)
        for y in range(max(0, ya), min(H, yb)):
            for x in range(max(0, xa), min(W, xb)):
                self.blend(x, y, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
        cx, cy, rx, ry = cx * SCALE, cy * SCALE, rx * SCALE, ry * SCALE
        reach = max(rx, ry) + 2
        cosr, sinr = math.cos(rot), math.sin(rot)
        for y in range(int(cy - reach), int(cy + reach) + 1):
            for x in range(int(cx - reach), int(cx + reach) + 1):
                dx, dy = x - cx, y - cy
                u = dx * cosr + dy * sinr
                v = -dx * sinr + dy * cosr
                if (u / rx) ** 2 + (v / ry) ** 2 <= 1.0:
                    self.blend(x, y, color, alpha)

    def ring(self, cx, cy, rx, ry, width, color, alpha=1.0, rot=0.0,
             start=0.0, end=math.tau):
        steps = max(64, int(max(rx, ry) * SCALE * 2))
        for i in range(steps + 1):
            t = start + (end - start) * i / steps
            x = cx + rx * math.cos(t) * math.cos(rot) - ry * math.sin(t) * math.sin(rot)
            y = cy + rx * math.cos(t) * math.sin(rot) + ry * math.sin(t) * math.cos(rot)
            self.ellipse(x, y, width / 2, width / 2, color, alpha)

    def polygon(self, points, color, alpha=1.0):
        pts = [(x * SCALE, y * SCALE) for x, y in points]
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(H, int(max(ys)) + 1)):
            nodes = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for a, b in zip(nodes[::2], nodes[1::2]):
                for x in range(max(0, int(a)), min(W, int(b) + 1)):
                    self.blend(x, y, color, alpha)

    def line(self, x1, y1, x2, y2, width, color, alpha=1.0):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist * SCALE))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         width / 2, width / 2, color, alpha)

    def curve(self, points, width, color, alpha=1.0):
        pts = [points[0]] + list(points) + [points[-1]]
        for a, b, c, d in zip(pts, pts[1:], pts[2:], pts[3:]):
            for i in range(25):
                t = i / 24
                t2, t3 = t * t, t * t * t
                x = 0.5 * ((2 * b[0]) + (-a[0] + c[0]) * t +
                           (2 * a[0] - 5 * b[0] + 4 * c[0] - d[0]) * t2 +
                           (-a[0] + 3 * b[0] - 3 * c[0] + d[0]) * t3)
                y = 0.5 * ((2 * b[1]) + (-a[1] + c[1]) * t +
                           (2 * a[1] - 5 * b[1] + 4 * c[1] - d[1]) * t2 +
                           (-a[1] + 3 * b[1] - 3 * c[1] + d[1]) * t3)
                self.ellipse(x, y, width / 2, width / 2, color, alpha)

    def downsample(self):
        out = bytearray(SIZE * SIZE * 3)
        for y in range(SIZE):
            for x in range(SIZE):
                total = [0, 0, 0]
                for dy in range(SCALE):
                    base = ((y * SCALE + dy) * W + x * SCALE) * 3
                    for dx in range(SCALE):
                        i = base + dx * 3
                        total[0] += self.px[i]
                        total[1] += self.px[i + 1]
                        total[2] += self.px[i + 2]
                j = (y * SIZE + x) * 3
                n = SCALE * SCALE
                out[j], out[j + 1], out[j + 2] = (total[0] // n, total[1] // n, total[2] // n)
        return bytes(out)


def write_png(path, rgb):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + rgb[y * SIZE * 3:(y + 1) * SIZE * 3]
                   for y in range(SIZE))
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return png


INK = (64, 43, 36)
WALL_TOP = (250, 231, 199)
WALL_BOT = (243, 205, 164)
FLOOR = (178, 116, 72)
FLOOR_DARK = (150, 92, 55)
RUG = (116, 160, 166)
RUG_EDGE = (88, 128, 136)
CAT = (244, 164, 92)
CAT_DARK = (205, 116, 58)
CREAM = (255, 240, 214)
PINK = (244, 151, 151)
COFFEE = (92, 52, 30)
COFFEE_LIGHT = (139, 86, 48)
MUG = (54, 132, 140)
MUG_DARK = (38, 98, 108)
WHITE = (255, 252, 244)


def draw():
    c = Canvas()

    for y in range(700):
        t = y / 700
        c.rect(0, y, 960, y + 1,
               tuple(_clamp(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                     for i in range(3)))
    c.rect(0, 700, 960, 960, FLOOR)
    for y in (742, 792, 848, 910):
        c.line(0, y, 960, y - 8, 4, FLOOR_DARK, 0.55)
    for x in range(-80, 1040, 170):
        c.line(x, 700, x - 55, 960, 3, FLOOR_DARK, 0.35)
    c.rect(0, 688, 960, 706, (214, 164, 112))

    # Framed picture of a fish, pointedly not a coffee cup.
    c.rect(96, 92, 330, 292, (122, 78, 52))
    c.rect(112, 108, 314, 276, (205, 232, 226))
    c.ellipse(205, 192, 68, 34, (240, 151, 92))
    c.polygon([(262, 192), (302, 158), (302, 226)], (240, 151, 92))
    c.ellipse(178, 184, 7, 7, INK)
    c.curve([(140, 238), (180, 224), (220, 240), (268, 226)], 5, (90, 150, 158), 0.8)

    # Sunny window on the right.
    c.rect(650, 76, 884, 330, (122, 78, 52))
    c.rect(666, 92, 868, 314, (190, 224, 238))
    c.ellipse(800, 150, 42, 42, (255, 214, 104))
    c.ellipse(724, 268, 74, 30, (250, 250, 246), 0.9)
    c.ellipse(792, 252, 62, 34, (250, 250, 246), 0.9)
    c.line(767, 92, 767, 314, 10, (122, 78, 52))
    c.line(666, 203, 868, 203, 10, (122, 78, 52))

    # Rug.
    c.ellipse(480, 828, 430, 112, RUG_EDGE)
    c.ellipse(480, 822, 408, 100, RUG)
    c.ring(480, 822, 350, 78, 6, (238, 220, 184), 0.65)
    c.ring(480, 822, 270, 56, 5, (238, 220, 184), 0.45)

    c.ellipse(390, 842, 235, 48, (70, 42, 30), 0.22)
    c.ellipse(735, 800, 150, 34, (70, 42, 30), 0.20)

    # Spilled coffee puddle, splashes and incriminating paw prints.
    c.ellipse(720, 828, 205, 52, COFFEE)
    c.ellipse(610, 806, 105, 34, COFFEE)
    c.ellipse(822, 796, 92, 30, COFFEE)
    c.ellipse(700, 812, 120, 24, COFFEE_LIGHT, 0.75)
    c.ellipse(660, 802, 42, 9, (205, 150, 96), 0.8)
    for x, y, r in ((512, 846, 13), (548, 872, 9), (884, 850, 12),
                    (906, 812, 8), (586, 764, 8), (852, 884, 10)):
        c.ellipse(x, y, r, r * 0.55, COFFEE, 0.9)
    for x, y, rot in ((548, 790, -0.5), (500, 822, -0.4)):
        c.ellipse(x, y, 15, 11, COFFEE, 0.75, rot)
        for dx, dy in ((-14, -12), (0, -17), (14, -12)):
            c.ellipse(x + dx, y + dy, 5, 7, COFFEE, 0.75)

    # Tail curling around the front.
    c.curve([(250, 760), (205, 825), (300, 872), (455, 866), (545, 828)], 46, CAT_DARK)
    c.curve([(250, 756), (212, 818), (305, 862), (450, 856), (538, 822)], 34, CAT)
    for x, y in ((300, 856), (385, 862), (468, 848)):
        c.line(x, y - 14, x + 8, y + 14, 10, CAT_DARK, 0.8)

    # Haunches, torso, belly.
    c.ellipse(392, 712, 178, 150, CAT)
    c.ellipse(392, 622, 138, 168, CAT)
    c.ellipse(392, 668, 88, 128, CREAM)
    for x, y, dx in ((272, 620, 34), (266, 676, 38), (512, 620, -34), (518, 676, -38)):
        c.line(x, y, x + dx, y + 18, 13, CAT_DARK, 0.85)
    for x in (338, 446):
        c.ellipse(x, 742, 34, 96, CAT)
        c.ellipse(x, 830, 44, 24, CREAM)
        c.line(x - 13, 818, x - 13, 840, 4, CAT_DARK, 0.7)
        c.line(x + 13, 818, x + 13, 840, 4, CAT_DARK, 0.7)
    # One paw raised in a tiny "who, me?" gesture.
    c.curve([(500, 650), (566, 618), (596, 560)], 42, CAT)
    c.ellipse(600, 548, 34, 40, CREAM, 1.0, -0.35)
    for dx in (-18, 0, 18):
        c.ellipse(600 + dx, 522, 8, 12, PINK)

    # Ears and head.
    c.polygon([(282, 392), (300, 268), (392, 344)], CAT)
    c.polygon([(502, 392), (484, 268), (392, 344)], CAT)
    c.polygon([(304, 366), (314, 300), (366, 344)], PINK)
    c.polygon([(480, 366), (470, 300), (418, 344)], PINK)
    c.ellipse(392, 452, 158, 138, CAT)
    c.ellipse(392, 516, 104, 72, CREAM)
    for x in (348, 392, 436):
        c.line(x, 330, x + (x - 392) // 6, 378, 12, CAT_DARK, 0.85)
    c.line(248, 470, 292, 482, 10, CAT_DARK, 0.8)
    c.line(536, 470, 492, 482, 10, CAT_DARK, 0.8)

    # Halo of absolute innocence.
    c.ring(392, 262, 82, 22, 13, (255, 205, 82), 0.95)
    c.ring(392, 262, 82, 22, 5, (255, 238, 170), 0.95)

    # Huge eyes glancing up and away from the scene of the crime.
    for x in (330, 454):
        c.ellipse(x, 452, 42, 52, WHITE)
        c.ellipse(x - 14, 438, 25, 34, (86, 140, 92))
        c.ellipse(x - 16, 438, 13, 24, INK)
        c.ellipse(x - 24, 424, 8, 10, WHITE)
        c.ellipse(x - 6, 456, 4, 5, WHITE, 0.9)
        c.curve([(x - 40, 424), (x - 12, 402), (x + 34, 420)], 7, INK)
    c.curve([(292, 382), (330, 368), (368, 380)], 7, CAT_DARK)
    c.curve([(416, 380), (454, 368), (492, 382)], 7, CAT_DARK)
    c.ellipse(282, 516, 30, 16, PINK, 0.55)
    c.ellipse(502, 516, 30, 16, PINK, 0.55)
    c.polygon([(378, 508), (406, 508), (392, 524)], (226, 110, 116))
    c.ellipse(392, 548, 15, 18, INK)
    c.ellipse(392, 556, 9, 9, (176, 84, 92))
    for x1, y1, x2, y2 in ((300, 510, 196, 492), (300, 532, 202, 540),
                           (484, 510, 588, 492), (484, 532, 582, 540)):
        c.line(x1, y1, x2, y2, 4, (120, 88, 70), 0.75)

    # The mug, freshly toppled on its side, still dripping.
    c.ring(842, 706, 58, 52, 24, MUG_DARK, 1.0, 0.5, -1.2, 2.4)
    c.polygon([(646, 650), (838, 618), (858, 742), (664, 786)], MUG)
    c.polygon([(646, 650), (838, 618), (846, 676), (654, 712)], (86, 168, 176))
    c.polygon([(716, 640), (752, 634), (764, 762), (728, 770)], CREAM, 0.92)
    c.polygon([(786, 628), (806, 625), (820, 748), (800, 752)], (240, 151, 92), 0.95)
    c.ellipse(652, 718, 30, 70, MUG_DARK, 1.0, 0.12)
    c.ellipse(650, 718, 21, 58, COFFEE, 1.0, 0.12)
    c.ellipse(646, 690, 9, 24, COFFEE_LIGHT, 0.85, 0.12)
    c.ellipse(848, 680, 20, 63, MUG_DARK, 1.0, 0.12)
    c.ellipse(850, 680, 12, 50, (86, 168, 176), 1.0, 0.12)
    c.polygon([(632, 752), (656, 742), (640, 820), (606, 822)], COFFEE)
    c.ellipse(626, 790, 10, 26, COFFEE_LIGHT, 0.8)
    c.ellipse(612, 838, 9, 13, COFFEE)
    for x in (690, 760):
        c.curve([(x, 756), (x - 16, 716), (x + 14, 682), (x - 6, 646)], 7, WHITE, 0.55)

    return c


def main():
    path = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    canvas = draw()
    png = write_png(path, canvas.downsample())
    # Validate the artifact we just produced: real PNG, square, 960x960.
    assert png[:8] == b"\x89PNG\r\n\x1a\n", "output is not a PNG"
    width, height = struct.unpack(">II", png[16:24])
    assert (width, height) == (960, 960), f"expected 960x960, got {width}x{height}"
    assert os.path.getsize(path) == len(png) > 10_000, "PNG on disk looks truncated"
    print(f"wrote {path} ({SIZE}x{SIZE})")


if __name__ == "__main__":
    main()
