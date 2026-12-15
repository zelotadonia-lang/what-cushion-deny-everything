#!/usr/bin/env python3
"""What Cushion? -- an editorial cartoon drawn by a tiny vector rasterizer.

A golden retriever sits proudly on the exploded remains of a sofa cushion,
one paw raised in denial. Pure standard library: the picture is rasterized
from polygons, ellipses and thick strokes at 2x, box-downscaled, and written
as a PNG to /output/entry.png.
"""
import math
import os
import struct
import sys
import zlib

SS = 2                      # supersampling factor
SIZE = 1024                 # final picture is SIZE x SIZE
W = SIZE * SS
buf = bytearray(W * W * 3)

INK = (38, 50, 56)
WALL = (247, 232, 201)
WALL_SHADE = (238, 217, 176)
FLOOR = (196, 138, 92)
FLOOR_LINE = (168, 112, 70)
RUG = (178, 84, 60)
RUG_IN = (196, 104, 76)
SOFA = (31, 111, 107)
SOFA_LIGHT = (43, 133, 127)
SOFA_DARK = (23, 86, 84)
COVER = (192, 71, 52)       # torn cushion cover
COVER_DARK = (158, 54, 40)
FLUFF = (255, 253, 248)
FLUFF_SHADE = (214, 222, 228)
GOLD = (232, 163, 61)
GOLD_DARK = (198, 122, 40)
GOLD_DEEP = (172, 100, 32)
CREAM = (252, 238, 205)
PINK = (214, 120, 110)
RED = (190, 52, 48)


def span(y, x0, x1, color):
    if x1 < x0 or y < 0 or y >= W:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    i = (y * W + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)


def rect(x0, y0, x1, y1, color):
    for y in range(int(y0 * SS), int(y1 * SS) + 1):
        span(y, int(x0 * SS), int(x1 * SS), color)


def ellipse(cx, cy, rx, ry, color):
    cy, ry = cy * SS, ry * SS
    for y in range(int(cy - ry), int(cy + ry) + 1):
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * SS * math.sqrt(1 - t * t)
        span(y, int(cx * SS - dx), int(cx * SS + dx), color)


def poly(points, color):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        yc = y + 0.5
        xs = []
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for a, b in zip(xs[::2], xs[1::2]):
            span(y, int(a), int(b), color)


def disc(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def stroke(points, width, color, closed=False):
    pts = list(points) + ([points[0]] if closed else [])
    r = width / 2
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist / max(2.0, r * 0.7)))
        for i in range(steps + 1):
            t = i / steps
            disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color)


def limb(points, width, color, outline=9):
    stroke(points, width + outline * 2, INK)
    stroke(points, width, color)


def shape(points, color, outline=8):
    poly(points, color)
    if outline:
        stroke(points, outline, INK, closed=True)


def ellipse_shape(cx, cy, rx, ry, color, outline=8):
    ellipse(cx, cy, rx, ry, color)
    if outline:
        pts = [(cx + rx * math.cos(a), cy + ry * math.sin(a))
               for a in [i * math.pi / 40 for i in range(80)]]
        stroke(pts, outline, INK, closed=True)


def rounded(x0, y0, x1, y1, r):
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                       (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(9):
            a = math.radians(a0 + i * 11.25)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def blob(cx, cy, rx, ry, seed, color=FLUFF, outline=6, arcs=True):
    pts = []
    for i in range(30):
        a = i * math.pi / 15
        wob = 1 + 0.16 * math.sin(a * 3 + seed) + 0.10 * math.sin(a * 5 + seed * 2)
        pts.append((cx + rx * wob * math.cos(a), cy + ry * wob * math.sin(a)))
    poly(pts, color)
    if outline:
        stroke(pts, outline, (150, 163, 172), closed=True)
    if arcs:
        for k in range(3):
            ax = cx + rx * (0.45 * math.sin(seed + k * 2.1))
            ay = cy + ry * (0.35 * math.cos(seed * 1.3 + k * 1.7))
            arc = [(ax + rx * 0.30 * math.cos(t), ay + ry * 0.30 * math.sin(t))
                   for t in [math.radians(d) for d in range(200, 341, 20)]]
            stroke(arc, 5, FLUFF_SHADE)


def curve(p0, p1, p2, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        pts.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                    (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))
    return pts


# --- a small stroke font, just the letters the bubble needs -----------------
def _arc(cx, cy, rx, ry, a0, a1):
    step = 15 if a1 >= a0 else -15
    return [(cx + rx * math.cos(math.radians(d)), cy + ry * math.sin(math.radians(d)))
            for d in range(a0, a1 + step, step)]


GLYPHS = {
    'W': [[(0, 0), (2.6, 14), (5, 4), (7.4, 14), (10, 0)]],
    'h': [[(1, 0), (1, 14)], [(1, 10), (2.5, 7.5), (6.5, 7), (9, 9.5), (9, 14)]],
    'a': [_arc(4.6, 10.5, 3.8, 3.6, 0, 360), [(8.6, 7), (8.6, 14)]],
    't': [[(5, 2), (5, 11.5), (6.5, 13.5), (9, 13.8)], [(1, 6), (9, 6)]],
    'c': [_arc(5.2, 10.5, 4.0, 3.7, -50, -305)],
    'u': [[(1, 7), (1, 11), (3, 13.8), (6.5, 13.8), (9, 11.5), (9, 7)],
          [(9, 7), (9, 14)]],
    's': [[(8.6, 8.6), (6.5, 6.8), (3.2, 7), (1.6, 9.2), (3.4, 11.2),
           (7.2, 12), (8.8, 13.4), (6.4, 14.6), (2.2, 14.2), (1.2, 13)]],
    'i': [[(5, 7), (5, 14)], [(5, 3.4), (5, 3.6)]],
    'o': [_arc(5, 10.5, 4.1, 3.7, 0, 360)],
    'n': [[(1, 14), (1, 7)], [(1, 10), (2.5, 7.5), (6.5, 7), (9, 9.5), (9, 14)]],
    '?': [_arc(5, 4.6, 3.9, 3.6, 180, 430) + [(5, 9.6)], [(5, 13.2), (5, 13.6)]],
    ' ': [],
}


def text(s, cx, cy, height, color=INK):
    scale = height / 14.0
    width = len(s) * 12 * scale
    x = cx - width / 2
    for ch in s:
        for line in GLYPHS[ch]:
            pts = [(x + px * scale, cy + py * scale) for px, py in line]
            stroke(pts, max(5.0, height * 0.13), color)
        x += 12 * scale


def draw():
    # room
    rect(0, 0, SIZE, 806, WALL)
    rect(0, 760, SIZE, 806, WALL_SHADE)
    rect(0, 806, SIZE, SIZE, FLOOR)
    for y in (856, 916, 976):
        stroke([(0, y), (SIZE, y)], 4, FLOOR_LINE)
    ellipse(512, 912, 442, 96, RUG)
    ellipse(512, 912, 372, 72, RUG_IN)

    # crooked picture frame, fluff on its corner
    frame = [(96, 96), (296, 76), (310, 238), (110, 258)]
    shape(frame, (250, 246, 232), outline=10)
    inner = [(118, 114), (278, 97), (290, 220), (130, 238)]
    poly(inner, (168, 205, 214))
    poly([(130, 238), (200, 160), (252, 205), (290, 220)], (110, 160, 110))
    disc(248, 132, 22, (244, 190, 80))
    blob(302, 84, 34, 24, 1.7)

    # sofa back and its three cushions
    shape(rounded(128, 322, 896, 712, 56), SOFA, outline=10)
    shape(rounded(168, 362, 392, 668, 40), SOFA_LIGHT, outline=7)
    shape(rounded(632, 362, 856, 668, 40), SOFA_LIGHT, outline=7)
    shape(rounded(344, 352, 680, 676, 40), COVER, outline=7)
    # seat base and legs
    shape(rounded(150, 682, 874, 834, 34), SOFA_DARK, outline=10)
    rect(196, 834, 232, 884, INK)
    rect(792, 834, 828, 884, INK)

    # torn cushion cover: two jagged flaps either side of the mound
    left_flap = [(196, 742), (330, 700), (392, 726), (356, 748), (398, 768),
                 (340, 792), (380, 820), (250, 832), (196, 806)]
    right_flap = [(828, 742), (694, 700), (632, 726), (668, 748), (626, 768),
                  (684, 792), (644, 820), (774, 832), (828, 806)]
    shape(left_flap, COVER, outline=8)
    shape(right_flap, COVER, outline=8)
    for flap in (left_flap, right_flap):
        for (x1, y1), (x2, y2) in zip(flap[1:5], flap[2:6]):
            for i in range(4):
                t = i / 4
                disc(x1 + (x2 - x1) * t - 14, y1 + (y2 - y1) * t + 8, 4, CREAM)

    # tail first, sweeping out over the right flap, fluff on its tip
    limb(curve((618, 742), (742, 830), (836, 776)), 46, GOLD)
    blob(842, 768, 42, 32, 4.2)

    # the fluff mound he has enthroned himself on
    blob(512, 726, 318, 148, 0.6)
    blob(300, 776, 150, 74, 2.3)
    blob(724, 776, 150, 74, 5.1)
    blob(512, 668, 238, 104, 3.4)
    # bumpy front edge so the mound reads as stuffing, not a sheet
    for cx, seed in ((330, 1.2), (448, 2.8), (576, 4.4), (694, 0.7)):
        blob(cx, 838, 86, 40, seed)

    # sofa arms over the drift, fluff settling on them
    shape(rounded(92, 516, 244, 820, 52), SOFA, outline=10)
    shape(rounded(780, 516, 932, 820, 52), SOFA, outline=10)
    ellipse_shape(168, 528, 78, 40, SOFA_LIGHT, outline=8)
    ellipse_shape(856, 528, 78, 40, SOFA_LIGHT, outline=8)
    blob(160, 500, 66, 36, 1.1)
    blob(868, 494, 60, 34, 2.9)

    # dog: haunches, body, chest
    ellipse_shape(386, 730, 96, 78, GOLD_DARK)
    ellipse_shape(638, 730, 96, 78, GOLD_DARK)
    ellipse_shape(512, 624, 158, 176, GOLD, outline=10)
    ellipse(512, 656, 92, 128, CREAM)
    # planted front leg, paw pressed into the fluff
    limb([(448, 648), (444, 768)], 68, GOLD)
    ellipse_shape(444, 786, 52, 32, GOLD)
    for dx in (-18, 0, 18):
        stroke([(444 + dx, 770), (444 + dx, 792)], 5, GOLD_DEEP)
    # raised paw: the denial itself
    limb(curve((606, 588), (676, 540), (706, 478)), 60, GOLD)
    ellipse_shape(716, 452, 56, 66, GOLD, outline=9)
    ellipse(716, 474, 26, 22, PINK)
    for dx, dy in ((-34, 424), (-12, 410), (12, 410), (34, 424)):
        ellipse(716 + dx, dy, 13, 17, PINK)
    for dx in (-46, 46):
        stroke(curve((716 + dx, 452), (716 + dx * 1.5, 436),
                     (716 + dx * 1.7, 416)), 6, INK)

    # collar and tag
    stroke(curve((428, 512), (512, 556), (596, 512)), 30, RED)
    disc(512, 548, 20, (244, 190, 80))
    stroke([(512, 540), (512, 556)], 5, GOLD_DEEP)

    # head
    ear_l = [(410, 288), (332, 322), (316, 456), (348, 556), (416, 532),
             (436, 420), (432, 326)]
    ear_r = [(614, 288), (692, 322), (708, 456), (676, 556), (608, 532),
             (588, 420), (592, 326)]
    shape(ear_l, GOLD_DARK, outline=9)
    shape(ear_r, GOLD_DARK, outline=9)
    ellipse_shape(512, 386, 156, 142, GOLD, outline=10)
    ellipse(512, 300, 104, 62, (240, 182, 92))
    # muzzle
    ellipse(512, 456, 96, 64, CREAM)
    ellipse_shape(512, 430, 36, 26, INK, outline=0)
    ellipse(500, 420, 12, 7, (120, 134, 142))
    stroke([(512, 454), (512, 472)], 6, INK)
    # flat, unbothered mouth with one smug hook
    stroke([(468, 486), (512, 480), (552, 484), (566, 472)], 7, INK)
    # eyes: heavy lids, pupils slid sideways away from the evidence
    for cx in (448, 576):
        ellipse_shape(cx, 378, 30, 34, (255, 255, 255), outline=6)
        disc(cx + 13, 382, 15, INK)
        disc(cx + 18, 375, 5, (255, 255, 255))
    # raised innocent brows
    stroke(curve((408, 322), (448, 302), (488, 320)), 9, GOLD_DEEP)
    stroke(curve((536, 320), (576, 302), (616, 322)), 9, GOLD_DEEP)
    # fluff wig and a strand still hanging from his mouth
    blob(452, 252, 62, 40, 0.9)
    blob(540, 236, 70, 44, 2.6)
    blob(612, 262, 48, 34, 4.8)
    stroke(curve((470, 488), (452, 516), (458, 544)), 7, FLUFF_SHADE)
    blob(448, 548, 20, 28, 1.4)

    # airborne fluff and drifts on the floor, paw prints leading away
    for cx, cy, r, seed in ((238, 330, 40, 0.4), (856, 348, 34, 1.9),
                            (150, 452, 28, 3.1), (902, 640, 38, 5.6),
                            (300, 180, 26, 2.2)):
        blob(cx, cy, r, r * 0.72, seed)
    blob(196, 892, 118, 44, 3.8)
    blob(838, 900, 108, 42, 0.2)
    # a torn scrap of cover on the rug, stitching still attached
    scrap = [(128, 856), (196, 838), (214, 872), (176, 884), (188, 912),
             (120, 906), (104, 878)]
    shape(scrap, COVER, outline=6)
    for i in range(4):
        disc(132 + i * 18, 858 + (i % 2) * 8, 3.5, CREAM)
    for cx, cy in ((300, 884), (372, 916), (652, 916), (724, 884)):
        ellipse(cx, cy, 17, 12, (196, 176, 150))
        for dx in (-16, 0, 16):
            ellipse(cx + dx, cy - 16, 6, 8, (196, 176, 150))

    # speech bubble: the whole defence
    poly([(648, 238), (596, 330), (700, 262)], FLUFF)
    stroke([(648, 238), (596, 330)], 8, INK)
    stroke([(596, 330), (700, 262)], 8, INK)
    ellipse_shape(758, 142, 218, 110, FLUFF, outline=9)
    text("What", 758, 76, 54)
    text("cushion?", 758, 140, 54)


def write_png(path):
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)
        top = (2 * y) * W * 3
        bot = (2 * y + 1) * W * 3
        for x in range(SIZE):
            i = top + 2 * x * 3
            j = bot + 2 * x * 3
            for c in range(3):
                raw.append((buf[i + c] + buf[i + 3 + c] +
                            buf[j + c] + buf[j + 3 + c]) // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    draw()
    if len(sys.argv) > 1:
        out = sys.argv[1]
    elif os.path.isdir("/output") or os.access("/", os.W_OK):
        os.makedirs("/output", exist_ok=True)
        out = "/output/entry.png"
    else:
        out = "entry.png"
    size = write_png(out)
    print(f"wrote {out} {SIZE}x{SIZE} {size} bytes")


if __name__ == "__main__":
    main()
