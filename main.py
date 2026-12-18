#!/usr/bin/env python3
"""Brewed to Perfection: a sleepy owl barista's first latte art.

Pure-stdlib storybook illustration renderer. Draws flat vector shapes on a
2x supersampled canvas with scanline fills, box-downsamples to 1024x1024,
and writes a PNG using only zlib + struct.
"""
import math
import os
import struct
import zlib

S = 1024          # output size
SS = 2            # supersample factor
W = S * SS


def C(hexstr):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# palette: warm morning cafe, caramel / coffee / sage / terracotta
INK = C("5b3a26")
WALL_T = C("f8e7c9")
WALL_B = C("f0cf9f")
WOOD = C("9a653f")
WOOD_D = C("7c4e2e")
WOOD_L = C("c08a55")
CREAM = C("fff3dd")
PAPER = C("ffedcb")
OWL = C("a06a42")
OWL_D = C("7e502e")
OWL_L = C("bd8757")
FACE = C("f6ddb4")
APRON = C("7d9b76")
APRON_D = C("5f7d59")
TERRA = C("c65f3d")
TERRA_D = C("a84a2d")
COFFEE = C("4a2a18")
COFFEE_L = C("6b4023")
FOAM = C("fff6e3")
MILK = C("ffffff")
STEEL = C("d9dee2")
STEEL_D = C("aeb8bf")
PINK = C("f2a18e")
ORANGE = C("e8913a")
SKY_T = C("bfe0ea")
SKY_B = C("ffd9a8")
SUN = C("ffca6a")
LEAF = C("7d9b76")
ZZZ = C("7a5c8f")
DROP = C("8fc7dd")


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * W * 3)

    def span(self, y, x0, x1, col):
        if y < 0 or y >= W:
            return
        x0 = max(0, int(round(x0)))
        x1 = min(W - 1, int(round(x1)))
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        self.buf[i:i + n * 3] = bytes(col) * n

    def rect(self, x, y, w, h, col):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, col)

    def poly(self, pts, col):
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(W - 1, int(math.ceil(max(ys))))
        n = len(p)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1e = p[i]
                x2, y2e = p[(i + 1) % n]
                if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                    xs.append(x1 + (yc - y1e) * (x2 - x1) / (y2e - y1e))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], col)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        pts = []
        cr, sr = math.cos(rot), math.sin(rot)
        for i in range(72):
            a = 2 * math.pi * i / 72
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        self.poly(pts, col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def rrect(self, x, y, w, h, r, col):
        pts = []
        for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                           (x + r, y + h - r, 90), (x + r, y + r, 180)):
            for i in range(9):
                a = math.radians(a0 + i * 11.25)
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.poly(pts, col)

    def line(self, p1, p2, width, col):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * width / 2, dx / ln * width / 2
        self.poly([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
                   (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)], col)
        self.circle(p1[0], p1[1], width / 2, col)
        self.circle(p2[0], p2[1], width / 2, col)

    def path(self, pts, width, col, taper=False):
        for i in range(len(pts) - 1):
            w = width
            if taper:
                w = width * (1.0 - 0.55 * i / max(1, len(pts) - 2))
            self.line(pts[i], pts[i + 1], w, col)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col, rot=0.0):
        steps = max(8, int(abs(a1 - a0) / 6))
        pts = []
        cr, sr = math.cos(rot), math.sin(rot)
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        self.path(pts, width, col)


def bez(p0, p1, p2, p3, n=28):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def grow(pts, cx, cy, d):
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        ln = math.hypot(dx, dy) or 1.0
        out.append((x + dx / ln * d, y + dy / ln * d))
    return out


FONT = {
    "F": ["11111", "10000", "11110", "10000", "10000", "10000", "10000"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    " ": ["00000"] * 7,
}


def text(cv, s, cx, cy, scale, col):
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    y = cy - 3.5 * scale
    for ch in s:
        glyph = FONT.get(ch, FONT[" "])
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == "1":
                    cv.rect(x + c * scale, y + r * scale,
                            scale + 0.6, scale + 0.6, col)
        x += 6 * scale


def heart_pts(cx, cy, size, rot_deg, squash=1.0, lopsided=0.0):
    """Parametric heart; lopsided>0 inflates the left lobe, shrinks the
    right one and bends the tail sideways: the crooked gag."""
    pts = []
    rot = math.radians(rot_deg)
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(90):
        t = 2 * math.pi * i / 90
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t) -
             2 * math.cos(3 * t) - math.cos(4 * t))
        if lopsided:
            x *= (1.0 + lopsided) if x < 0 else (1.0 - 0.55 * lopsided)
            x += lopsided * 9.0 * max(0.0, -y) / 17.0   # tail slides aside
        x *= size / 17.0
        y *= -size / 17.0
        pts.append((cx + x * cr - y * sr, cy + (x * sr + y * cr) * squash))
    return pts


def draw():
    cv = Canvas()
    # ---- wall gradient + soft stripes ----
    for y in range(S):
        t = y / S
        col = tuple(int(WALL_T[i] + (WALL_B[i] - WALL_T[i]) * t)
                    for i in range(3))
        cv.rect(0, y, S, 1, col)
    for x in range(40, S, 128):
        cv.rect(x, 0, 34, 760, C("f6ddb2"))

    # ---- arched dawn window, left ----
    cv.rrect(56, 84, 272, 452, 120, WOOD_D)
    cv.rrect(72, 100, 240, 420, 108, SKY_B)
    cv.rrect(72, 100, 240, 210, 108, SKY_T)
    cv.rect(72, 300, 240, 60, C("f7d9ae"))
    cv.circle(138, 212, 52, C("ffd98f"))
    cv.circle(138, 212, 40, SUN)
    cv.poly([(72, 520), (72, 470), (150, 438), (230, 468), (312, 452),
             (312, 520)], C("a8bf8a"))
    cv.poly([(72, 520), (72, 496), (170, 470), (260, 494), (312, 484),
             (312, 520)], C("8fae74"))
    cv.rect(184, 100, 14, 420, WOOD_D)
    cv.rect(72, 308, 240, 14, WOOD_D)
    cv.rrect(44, 528, 296, 26, 10, WOOD)
    # tiny plant on the sill
    cv.poly([(116, 530), (164, 530), (156, 494), (124, 494)], TERRA)
    cv.rect(112, 486, 56, 12, TERRA_D)
    for dx, dy, r in ((-18, -26, 16), (2, -42, 19), (22, -24, 15), (0, -14, 14)):
        cv.circle(140 + dx, 486 + dy, r, LEAF)

    # ---- sign: FIRST LATTE! ----
    cv.line((640, 0), (640, 66), 5, INK)
    cv.line((902, 0), (902, 66), 5, INK)
    cv.rrect(566, 62, 412, 92, 18, WOOD_D)
    cv.rrect(578, 74, 388, 68, 12, PAPER)
    text(cv, "FIRST LATTE!", 772, 108, 5.1, C("8a4b2a"))

    # ---- shelf with cups, right ----
    cv.rrect(800, 262, 196, 16, 6, WOOD)
    for i, col in enumerate((TERRA, APRON, C("e3b34c"))):
        x = 822 + i * 60
        cv.rrect(x, 226, 40, 36, 7, col)
        cv.arc(x + 44, 244, 11, 13, -80, 80, 6, col)

    # ---- bunting ----
    pts = bez((316, 34), (420, 92), (500, 92), (560, 40), 40)
    cv.path(pts, 4, INK)
    cols = [TERRA, C("e3b34c"), APRON, PINK]
    for i in range(3, 40, 6):
        x, y = pts[i]
        cv.poly([(x - 17, y), (x + 17, y + 2), (x, y + 40)], cols[i % 4])

    # ---- counter ----
    cv.rect(0, 782, S, 242, WOOD_D)
    for x in range(60, S, 170):
        cv.rect(x, 800, 8, 210, C("6d4226"))
    cv.rrect(-20, 742, 1064, 58, 24, WOOD_L)
    cv.rrect(-20, 742, 1064, 20, 10, C("d3a06a"))

    # shadows on the counter top
    cv.ellipse(362, 772, 190, 26, C("b07c4c"))
    cv.ellipse(772, 842, 230, 30, C("a5713f"))

    # ================= OWL =================
    # tail feathers peeking out, left
    for i, ang in enumerate((-38, -18, 2)):
        a = math.radians(ang)
        tip = (238 + 120 * math.cos(a + 2.6), 660 + 120 * math.sin(a + 2.6))
        cv.poly([(262, 620), (300, 690), tip], OWL_D)
    # body
    cv.ellipse(362, 580, 158, 196, INK)
    cv.ellipse(362, 580, 150, 188, OWL)
    # left wing, hanging sleepily
    cv.ellipse(226, 600, 52, 128, INK, rot=0.28)
    cv.ellipse(226, 600, 45, 120, OWL_D, rot=0.28)
    for i in range(3):
        cv.arc(226, 560 + i * 46, 30, 34, 20, 160, 5, OWL, rot=0.28)
    # feet on the counter
    for fx in (300, 424):
        cv.ellipse(fx, 766, 44, 17, INK)
        cv.ellipse(fx, 764, 38, 14, ORANGE)
        for dx in (-22, 0, 22):
            cv.line((fx + dx, 758), (fx + dx, 772), 5, C("c96f22"))

    # apron over the belly
    apron = [(292, 486), (432, 486), (466, 716), (448, 744), (276, 744),
             (258, 716)]
    cv.poly(grow(apron, 362, 615, 7), INK)
    cv.poly(apron, APRON)
    cv.poly([(292, 486), (432, 486), (440, 560), (284, 560)], APRON_D)
    cv.line((306, 492), (330, 438), 17, APRON_D)     # neck straps
    cv.line((418, 492), (394, 438), 17, APRON_D)
    cv.rect(262, 612, 200, 15, APRON_D)              # waist band
    # waist bow at the side
    cv.ellipse(266, 618, 24, 14, APRON_D, rot=-0.6)
    cv.ellipse(270, 642, 22, 13, APRON_D, rot=0.7)
    cv.circle(278, 630, 10, C("4c6647"))
    # pocket with a tiny crooked heart + spoon
    cv.rrect(318, 652, 92, 66, 12, C("6d8a66"))
    cv.poly(heart_pts(352, 686, 21, 24, 1.0, 0.55), FOAM)
    cv.line((398, 668), (414, 632), 8, STEEL_D)
    cv.ellipse(417, 624, 11, 15, STEEL, rot=0.4)
    # name tag
    cv.rrect(300, 512, 58, 34, 7, CREAM)
    cv.circle(316, 529, 7, TERRA)
    cv.rect(330, 521, 20, 6, C("b08968"))
    cv.rect(330, 533, 14, 6, C("b08968"))
    # milk splodge on the apron
    cv.circle(300, 586, 13, MILK)
    cv.circle(316, 598, 8, MILK)
    cv.circle(288, 600, 7, MILK)

    # head
    # ruffled ear tufts: jagged spikes
    tuft_l = [(238, 268), (196, 176), (248, 214), (232, 150), (286, 202),
              (296, 142), (330, 208)]
    tuft_r = [(486, 268), (528, 176), (476, 214), (492, 150), (438, 202),
              (428, 142), (394, 208)]
    cv.poly(grow(tuft_l, 270, 220, 6), INK)
    cv.poly(tuft_l, OWL_D)
    cv.poly(grow(tuft_r, 454, 220, 6), INK)
    cv.poly(tuft_r, OWL_D)
    cv.ellipse(362, 348, 182, 168, INK)
    cv.ellipse(362, 348, 174, 160, OWL_L)
    # stray ruffled feathers on the cheeks
    for sx, sgn in ((196, -1), (528, 1)):
        for i in range(3):
            y = 360 + i * 34
            cv.poly([(sx, y), (sx + sgn * 30, y + 12), (sx, y + 26)], OWL_D)
    # heart-shaped face mask
    cv.ellipse(298, 348, 82, 88, FACE)
    cv.ellipse(426, 348, 82, 88, FACE)
    cv.poly([(240, 392), (484, 392), (362, 512)], FACE)
    cv.ellipse(362, 452, 74, 58, FACE)
    # one stray forehead feather curl
    cv.arc(362, 214, 26, 20, 190, 340, 7, OWL_D)
    # foam blob landed on a tuft
    cv.circle(452, 168, 20, MILK)
    cv.circle(476, 182, 14, MILK)
    cv.circle(430, 186, 12, MILK)

    # cheeks
    cv.ellipse(252, 424, 34, 20, PINK)
    cv.ellipse(472, 424, 34, 20, PINK)

    # left eye: half-shut and droopy (the sleepy one)
    cv.ellipse(298, 352, 47, 52, INK)
    cv.ellipse(298, 352, 41, 46, CREAM)
    cv.circle(306, 368, 19, C("3a2415"))
    cv.circle(312, 360, 6, MILK)
    lid = ([(250, 306), (346, 296), (348, 336)] +
           bez((348, 336), (322, 372), (276, 374), (252, 344), 18) +
           [(250, 306)])
    cv.poly(lid, OWL_L)                               # heavy eyelid
    cv.path(bez((254, 344), (292, 372), (322, 370), (344, 348), 20), 8, INK)
    for dx in (-30, -6, 20):                          # sleepy lashes
        cv.line((298 + dx, 366), (292 + dx, 382), 6, INK)
    cv.path(bez((256, 292), (298, 278), (330, 284), (342, 296), 16), 10,
            OWL_D)                                    # droopy brow
    # right eye: wide open, locked on the mug
    cv.ellipse(426, 348, 49, 55, INK)
    cv.ellipse(426, 348, 43, 49, CREAM)
    cv.circle(442, 360, 21, C("3a2415"))
    cv.circle(450, 350, 7, MILK)
    cv.circle(434, 372, 4, MILK)
    cv.arc(426, 344, 46, 52, 200, 335, 7, INK)
    cv.path(bez((384, 282), (420, 264), (456, 268), (472, 284), 16), 10,
            OWL_D)                                    # earnest raised brow
    # effort sweat drop
    cv.poly([(512, 286), (494, 322), (530, 322)], DROP)
    cv.circle(512, 322, 18, DROP)
    cv.circle(505, 316, 5, MILK)

    # beak, slightly open; tongue of concentration poking out sideways
    cv.poly([(362, 392), (332, 414), (362, 438), (392, 414)], INK)
    cv.poly([(362, 398), (340, 414), (362, 432), (384, 414)], ORANGE)
    cv.ellipse(392, 442, 15, 9, C("e87a8a"), rot=0.6)
    cv.line((384, 436), (400, 448), 3, C("c95a6e"))

    # Zzz drifting from the sleepy eye
    for zx, zy, zs, zw in ((186, 306, 15, 8), (140, 240, 21, 10),
                           (92, 162, 28, 13)):
        cv.path([(zx - zs, zy - zs), (zx + zs, zy - zs), (zx - zs, zy + zs),
                 (zx + zs, zy + zs)], zw, ZZZ)

    # right wing reaching out to the pitcher handle
    wing = bez((468, 540), (540, 520), (566, 492), (578, 462), 22)
    cv.path(wing, 62, INK)
    cv.path(wing, 52, OWL_D)
    for i in (6, 11, 16):
        x, y = wing[i]
        cv.arc(x, y + 8, 22, 20, 10, 170, 5, OWL)

    # ================= PITCHER (tilted, pouring) =================
    # handle first, wing tip grips it
    cv.arc(566, 448, 42, 52, 90, 285, 17, INK, rot=-0.5)
    cv.arc(566, 448, 42, 52, 90, 285, 10, STEEL_D, rot=-0.5)
    jug = [(560, 392), (646, 372), (676, 442), (652, 540), (576, 552),
           (540, 470)]
    cv.poly(grow(jug, 608, 462, 7), INK)
    cv.poly(jug, STEEL)
    cv.poly([(560, 392), (646, 372), (660, 420), (552, 438)], STEEL_D)
    # spout lip pointing at the mug
    cv.poly([(636, 374), (714, 412), (648, 438)], INK)
    cv.poly([(640, 384), (700, 412), (648, 428)], STEEL)
    # milk surface inside the tilted jug
    cv.ellipse(604, 396, 46, 17, MILK, rot=-0.22)
    cv.line((576, 452), (588, 530), 13, C("eef2f4"))  # highlight
    cv.circle(618, 486, 9, MILK)                      # dribble on the jug
    cv.circle(626, 512, 6, MILK)
    # wing fingers wrapped on the handle
    for i, (fx, fy) in enumerate(((548, 428), (540, 452), (542, 476))):
        cv.ellipse(fx, fy, 20, 13, OWL_D, rot=-0.5 + i * 0.25)

    # ================= MUG (big, foreground) =================
    # handle
    cv.arc(940, 672, 62, 96, -78, 78, 40, INK)
    cv.arc(940, 672, 62, 96, -78, 78, 27, TERRA_D)
    # saucer under the mug
    cv.ellipse(772, 836, 196, 30, INK)
    cv.ellipse(772, 832, 188, 26, CREAM)
    cv.ellipse(772, 830, 140, 17, C("ecd9b8"))
    # body
    body = [(592, 548), (952, 548), (936, 780), (900, 828), (644, 828),
            (608, 780)]
    cv.poly(grow(body, 772, 688, 7), INK)
    cv.poly(body, TERRA)
    cv.poly([(592, 548), (660, 548), (652, 828), (644, 828), (608, 780)],
            C("d4764f"))                              # side light
    cv.poly([(612, 754), (932, 754), (928, 772), (616, 772)], TERRA_D)
    for x in (664, 724, 820, 880):
        cv.circle(x, 724, 10, C("f2c49b"))
    cv.poly(heart_pts(772, 664, 30, 26, 1.0, 0.55), C("e8a37c"))
    # rim + coffee surface (seen from above at an angle)
    cv.ellipse(772, 548, 188, 64, INK)
    cv.ellipse(772, 548, 180, 57, CREAM)
    cv.ellipse(772, 548, 164, 49, COFFEE)
    cv.ellipse(724, 536, 84, 24, COFFEE_L)
    cv.ellipse(772, 548, 164, 49, COFFEE)
    cv.ellipse(700, 532, 52, 13, COFFEE_L)

    # ---- the hilariously crooked heart ----
    heart = heart_pts(762, 550, 102, 21, squash=0.42, lopsided=0.52)
    cv.poly(grow(heart, 762, 550, 5), C("e8cf9f"))
    cv.poly(heart, FOAM)
    # foam blob escaping toward the rim + drip down the mug front
    cv.ellipse(888, 572, 34, 15, FOAM, rot=0.35)
    cv.circle(918, 588, 13, FOAM)
    cv.path(bez((920, 592), (928, 640), (922, 686), (916, 716), 18), 15, FOAM)
    cv.circle(916, 724, 11, FOAM)
    # little foam dots trailing the heart's bent tail
    for x, y, r in ((846, 592, 10), (872, 600, 8), (664, 516, 9), (640, 528, 7)):
        cv.circle(x, y, r, FOAM)

    # ---- milk stream: pitcher spout -> coffee ----
    stream = bez((700, 416), (732, 456), (734, 498), (744, 540), 30)
    cv.path(stream, 17, C("e8cf9f"), taper=True)
    cv.path(stream, 12, MILK, taper=True)
    for x, y, r in ((706, 448, 6), (754, 492, 5), (720, 512, 5)):
        cv.circle(x, y, r, MILK)
    # splash crown where the stream lands
    for dx, dy, r in ((-20, -4, 10), (0, -12, 12), (20, -4, 10), (6, 4, 9)):
        cv.circle(742 + dx, 542 + dy, r, FOAM)

    # ---- steam curls ----
    for sx, ph, top in ((812, 0, 356), (902, 2, 330)):
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((sx + 24 * math.sin(t * 5.2 + ph),
                        500 - (500 - top) * t))
        cv.path(pts, 11, C("ffffff"))
        cv.path(pts, 6, C("fdf6e9"))

    # ---- counter props: beans, spoon, milk drops ----
    for x, y, rot in ((150, 786, 0.5), (198, 794, -0.4), (112, 796, 1.0),
                      (540, 796, 0.3), (576, 784, -0.8)):
        cv.ellipse(x, y, 17, 12, C("5a3520"), rot=rot)
        cv.arc(x, y, 13, 7, 0, 180, 4, C("3c2312"), rot=rot)
    cv.line((430, 798), (516, 788), 9, STEEL_D)
    cv.ellipse(532, 786, 20, 12, STEEL, rot=-0.15)
    for x, y, r in ((520, 776, 8), (556, 790, 6), (486, 792, 6)):
        cv.circle(x, y, r, MILK)

    return cv


def downsample(cv):
    """2x box downsample to 1024x1024 RGB bytes."""
    src = cv.buf
    out = bytearray(S * S * 3)
    stride = W * 3
    for y in range(S):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * S * 3
        for x in range(S):
            i = x * 6
            j = o + x * 3
            out[j] = (src[r0 + i] + src[r0 + i + 3] +
                      src[r1 + i] + src[r1 + i + 3] + 2) >> 2
            out[j + 1] = (src[r0 + i + 1] + src[r0 + i + 4] +
                          src[r1 + i + 1] + src[r1 + i + 4] + 2) >> 2
            out[j + 2] = (src[r0 + i + 2] + src[r0 + i + 5] +
                          src[r1 + i + 2] + src[r1 + i + 5] + 2) >> 2
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    row = S * 3
    for y in range(S):
        raw.append(0)
        raw += rgb[y * row:(y + 1) * row]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", S, S, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    data = png_bytes(downsample(draw()))
    try:
        os.makedirs("/output", exist_ok=True)
        with open("/output/entry.png", "wb") as f:
            f.write(data)
    except OSError:
        with open("entry.png", "wb") as f:
            f.write(data)


if __name__ == "__main__":
    main()
