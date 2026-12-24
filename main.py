#!/usr/bin/env python3
"""THE MIDNIGHT TEAPOT, No. 7 -- a giant teapot that is also a tea shop.

Pure-stdlib renderer (no Pillow/numpy): supersampled 2x software rasteriser
with filled shapes, alpha blending, a built-in 5x7 bitmap font and a
hand-rolled PNG encoder (zlib + struct). Deterministic: the only
pseudo-randomness (stars) uses a fixed seed.

Writes one 600x800 portrait PNG to $MAKEFUN_OUTPUT_DIR/entry.png when that
environment variable is set, otherwise /output/entry.png.
"""

import math
import os
import random
import struct
import zlib

# ---------------------------------------------------------------- canvas ---
SS = 2                      # supersampling factor (anti-aliasing)
OW, OH = 600, 800           # output size (portrait)
W, H = OW * SS, OH * SS    # device buffer size


class Canvas:
    """RGB bytearray canvas; all drawing coords are in output pixels."""

    def __init__(self):
        self.buf = bytearray(W * H * 3)

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 0.999:
            self.buf[base:base + n * 3] = bytes(color) * n
        else:
            r, g, b = color
            ia = 1.0 - alpha
            buf = self.buf
            for i in range(base, base + n * 3, 3):
                buf[i] = int(r * alpha + buf[i] * ia)
                buf[i + 1] = int(g * alpha + buf[i + 1] * ia)
                buf[i + 2] = int(b * alpha + buf[i + 2] * ia)

    # -- shapes ---------------------------------------------------------
    def rect(self, x, y, w, h, color, alpha=1.0):
        x0, x1 = round(x * SS), round((x + w) * SS) - 1
        for yy in range(round(y * SS), round((y + h) * SS)):
            self._span(yy, x0, x1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        if rx <= 0 or ry <= 0:
            return
        cy_d, ry_d = cy * SS, ry * SS
        for yy in range(math.floor(cy_d - ry_d), math.ceil(cy_d + ry_d) + 1):
            t = (yy + 0.5 - cy_d) / ry_d
            if abs(t) >= 1.0:
                continue
            half = rx * SS * math.sqrt(1.0 - t * t)
            self._span(yy, round(cx * SS - half), round(cx * SS + half) - 1,
                       color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def rrect(self, x, y, w, h, rad, color, alpha=1.0):
        rad = min(rad, w / 2, h / 2)
        self.rect(x + rad, y, w - 2 * rad, h, color, alpha)
        self.rect(x, y + rad, w, h - 2 * rad, color, alpha)
        for cx, cy in ((x + rad, y + rad), (x + w - rad, y + rad),
                       (x + rad, y + h - rad), (x + w - rad, y + h - rad)):
            self.circle(cx, cy, rad, color, alpha)

    def poly(self, pts, color, alpha=1.0):
        dev = [(px * SS, py * SS) for px, py in pts]
        ys = [p[1] for p in dev]
        for yy in range(math.floor(min(ys)), math.ceil(max(ys)) + 1):
            yc = yy + 0.5
            nodes = []
            for i in range(len(dev)):
                x0, y0 = dev[i]
                x1, y1 = dev[(i + 1) % len(dev)]
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    nodes.append(x0 + (yc - y0) / (y1 - y0) * (x1 - x0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, round(nodes[i]), round(nodes[i + 1]) - 1,
                           color, alpha)

    def thick_line(self, x0, y0, x1, y1, r, color, alpha=1.0, r1=None):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / max(1.0, r * 0.45)))
        for i in range(steps + 1):
            t = i / steps
            rr = r if r1 is None else r + (r1 - r) * t
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, rr,
                        color, alpha)

    def bezier(self, p0, p1, p2, r0, r1, color, alpha=1.0, p3=None):
        """Quadratic (or cubic if p3 given) thick curve, radius r0 -> r1."""
        pts = []
        for i in range(81):
            t = i / 80
            if p3 is None:
                x = ((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0]
                     + t * t * p2[0])
                y = ((1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1]
                     + t * t * p2[1])
            else:
                x = ((1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0]
                     + 3 * (1 - t) * t * t * p2[0] + t ** 3 * p3[0])
                y = ((1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1]
                     + 3 * (1 - t) * t * t * p2[1] + t ** 3 * p3[1])
            pts.append((x, y, r0 + (r1 - r0) * t))
        for x, y, r in pts:
            self.circle(x, y, r, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, r, color, alpha=1.0):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.circle(cx + rx * math.cos(a), cy + ry * math.sin(a), r,
                        color, alpha)


# ------------------------------------------------------------------ font ---
FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "D": "11100 10010 10001 10001 10001 10010 11100",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110",
    "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010",
    "X": "10001 01010 00100 00100 00100 01010 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100",
    "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110",
    "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111",
    "3": "11111 00010 00100 00010 00001 10001 01110",
    "4": "00010 00110 01010 10010 11111 00010 00010",
    "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110",
    "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110",
    "9": "01110 10001 10001 01111 00001 00010 01100",
    " ": "00000 00000 00000 00000 00000 00000 00000",
    "&": "01100 10010 10100 01000 10101 10010 01101",
    "!": "00100 00100 00100 00100 00100 00000 00100",
    ".": "00000 00000 00000 00000 00000 01100 01100",
    "-": "00000 00000 00000 01110 00000 00000 00000",
    "'": "00100 00100 01000 00000 00000 00000 00000",
}
FONT = {k: v.split() for k, v in FONT.items()}


def text_width(s, scale):
    return len(s) * 6 * scale - scale


def draw_text(cv, s, cx, y, scale, color, alpha=1.0):
    """Draw text centred horizontally on cx, top edge at y."""
    x = cx - text_width(s, scale) / 2
    pad = scale * 0.09
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[" "])
        for row_i, row in enumerate(glyph):
            for col_i, bit in enumerate(row):
                if bit == "1":
                    cv.rect(x + col_i * scale - pad, y + row_i * scale - pad,
                            scale + 2 * pad, scale + 2 * pad, color, alpha)
        x += 6 * scale


# --------------------------------------------------------------- palette ---
INK = (20, 32, 43)          # near-navy outline
SKY_TOP = (8, 34, 52)
SKY_LOW = (23, 82, 99)
CORAL = (224, 66, 43)       # teapot body
CORAL_DK = (176, 42, 32)
CORAL_LT = (244, 110, 74)
CREAM = (250, 238, 210)
GOLD = (240, 178, 62)
GLOW = (255, 201, 92)
GLOW_LT = (255, 226, 150)
TEAL_DOOR = (14, 58, 68)
PAVE = (38, 48, 61)
PAVE_DK = (28, 37, 48)
LEAF = (46, 138, 86)
LEAF_DK = (30, 102, 64)
TERRA = (190, 96, 58)
WHITE = (255, 252, 244)


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ------------------------------------------------------------ mini icons ---
def mini_teapot(cv, cx, cy, s, color):
    """Tiny teapot silhouette centred on (cx, cy), s ~ half-width."""
    cv.ellipse(cx, cy, s, s * 0.78, color)
    cv.poly([(cx - s * 0.75, cy - s * 0.25), (cx - s * 1.45, cy - s * 0.95),
             (cx - s * 1.15, cy - s * 0.1), (cx - s * 0.7, cy + s * 0.3)],
            color)
    cv.arc(cx + s * 0.95, cy, s * 0.5, s * 0.55, -1.25, 1.25, s * 0.17, color)
    cv.ellipse(cx, cy - s * 0.78, s * 0.45, s * 0.2, color)
    cv.circle(cx, cy - s * 1.0, s * 0.2, color)


def mini_cup(cv, cx, cy, s, color):
    cv.poly([(cx - s, cy - s * 0.55), (cx + s, cy - s * 0.55),
             (cx + s * 0.72, cy + s * 0.55), (cx - s * 0.72, cy + s * 0.55)],
            color)
    cv.arc(cx + s * 1.02, cy - s * 0.05, s * 0.42, s * 0.45, -1.2, 1.2,
           s * 0.16, color)
    cv.ellipse(cx, cy + s * 0.78, s * 1.15, s * 0.2, color)


def steam(cv, p0, p1, p2, p3, max_r):
    """Soft S-curve steam wisp: puffs that swell then taper, low alpha."""
    for i in range(61):
        t = i / 60
        x = ((1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0]
             + 3 * (1 - t) * t * t * p2[0] + t ** 3 * p3[0])
        y = ((1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1]
             + 3 * (1 - t) * t * t * p2[1] + t ** 3 * p3[1])
        r = max(1.5, max_r * math.sin(math.pi * (0.12 + 0.82 * t)) ** 0.8)
        # stamps overlap heavily along the curve, so keep alpha very low
        cv.circle(x, y, r, WHITE, 0.040)
        cv.circle(x, y, r * 0.55, WHITE, 0.050)


# ----------------------------------------------------------------- scene ---
def draw(cv):
    # ---- night sky ----------------------------------------------------
    for y in range(652):
        cv.rect(0, y, OW, 1, lerp(SKY_TOP, SKY_LOW, y / 652))
    rng = random.Random(7)
    for _ in range(110):
        x, y = rng.uniform(6, OW - 6), rng.uniform(6, 470)
        r = rng.uniform(0.9, 2.3)
        cv.circle(x, y, r, WHITE, rng.uniform(0.35, 0.95))
    # crescent moon, top-left
    cv.circle(84, 88, 40, GLOW, 0.20)
    cv.circle(84, 88, 34, CREAM)
    cv.circle(102, 76, 30, lerp(SKY_TOP, SKY_LOW, 76 / 652))
    cv.circle(72, 104, 5, (232, 214, 178))
    cv.circle(62, 84, 3.5, (232, 214, 178))

    # ---- distant rooftops ---------------------------------------------
    for x, w, top in ((0, 96, 548), (504, 96, 532)):
        cv.rect(x, top, w, 652 - top, (13, 47, 61))
        cv.poly([(x - 4, top), (x + w / 2, top - 34), (x + w + 4, top)],
                (10, 38, 50))
        for wx in range(x + 14, x + w - 12, 26):
            for wy in range(top + 18, 636, 34):
                if (wx * 7 + wy) % 3:
                    cv.rect(wx, wy, 11, 15, GLOW, 0.75)

    # ---- string of warm bulbs across the top --------------------------
    for p0, p1, p2 in (((14, 148), (160, 228), (300, 196)),
                       ((300, 196), (440, 228), (586, 148))):
        cv.bezier(p0, p1, p2, 1.6, 1.6, INK)
        for i in range(1, 8):
            t = i / 8
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            cv.thick_line(x, y, x, y + 9, 1.4, INK)
            cv.circle(x, y + 16, 11, GLOW, 0.28)
            cv.circle(x, y + 16, 6, GLOW_LT)
            cv.circle(x - 2, y + 14, 2, WHITE)

    # ---- pavement ------------------------------------------------------
    cv.rect(0, 652, OW, OH - 652, PAVE)
    cv.rect(0, 652, OW, 5, (86, 104, 122))
    for y in (700, 742, 788):
        cv.rect(0, y, OW, 3, PAVE_DK)
    for x_top, x_bot in ((60, -60), (170, 90), (300, 300), (430, 510),
                         (540, 660)):
        cv.thick_line(x_top, 657, x_bot, 800, 2.2, PAVE_DK)
    # warm reflections on the slabs (thin light streaks, not puddles)
    cv.ellipse(300, 698, 205, 15, CORAL, 0.13)
    cv.ellipse(178, 704, 58, 8, GLOW, 0.34)
    cv.ellipse(422, 704, 58, 8, GLOW, 0.34)
    cv.ellipse(300, 712, 42, 7, GLOW, 0.30)
    cv.ellipse(178, 724, 40, 5, GLOW, 0.16)
    cv.ellipse(422, 724, 40, 5, GLOW, 0.16)
    cv.ellipse(120, 762, 70, 9, (150, 190, 205), 0.16)
    cv.ellipse(486, 752, 58, 8, (150, 190, 205), 0.16)
    # ground shadow
    cv.ellipse(300, 672, 252, 30, (0, 0, 0), 0.35)

    # ---- handle (behind body edge) ------------------------------------
    cv.bezier((470, 352), (578, 372), (572, 528), 27, 27, INK,
              p3=(464, 540))
    cv.bezier((470, 352), (578, 372), (572, 528), 20, 20, CORAL,
              p3=(464, 540))
    cv.bezier((486, 368), (556, 392), (552, 500), 5, 5, CORAL_LT,
              p3=(484, 518))

    # ---- spout ---------------------------------------------------------
    cv.bezier((132, 408), (66, 392), (50, 322), 50, 24, INK)
    cv.bezier((132, 408), (66, 392), (50, 322), 43, 18, CORAL)
    cv.bezier((118, 384), (76, 366), (60, 330), 9, 5, CORAL_LT)
    cv.ellipse(50, 318, 21, 11, INK)          # spout mouth
    cv.ellipse(50, 318, 14, 6.5, (70, 24, 20))

    # ---- saucer the shop stands on ------------------------------------
    cv.ellipse(300, 646, 242, 33, INK)
    cv.ellipse(300, 643, 236, 30, CREAM)
    cv.ellipse(300, 640, 204, 21, (233, 205, 158))
    cv.ellipse(300, 638, 168, 15, (243, 222, 182))

    # ---- teapot body ---------------------------------------------------
    cv.ellipse(300, 438, 206, 186, INK)
    cv.ellipse(300, 438, 199, 179, CORAL)
    # shading: lit left, shadowed right and base
    cv.ellipse(188, 420, 62, 128, WHITE, 0.14)
    cv.arc(300, 438, 186, 166, 2.55, 3.65, 7, WHITE, 0.20)  # lit left rim
    cv.ellipse(452, 452, 58, 126, (90, 16, 12), 0.20)
    cv.ellipse(300, 592, 168, 42, (90, 16, 12), 0.16)
    # cream polka dots along the belly (behind door/windows)
    for i in range(13):
        a = math.radians(28 + i * 10.3)
        x = 300 + 178 * math.cos(a + math.pi / 2 + 0.0) * -1
        x = 300 - 178 * math.sin(math.radians(-62 + i * 10.3))
        y = 438 + 158 * math.cos(math.radians(-62 + i * 10.3))
        if abs(x - 300) > 62:
            cv.circle(x, y, 6, CREAM, 0.85)

    # ---- lid + knob ----------------------------------------------------
    cv.ellipse(300, 268, 118, 38, INK)
    cv.ellipse(300, 265, 112, 34, CORAL_DK)
    cv.ellipse(268, 252, 58, 15, CORAL_LT, 0.55)
    cv.rect(288, 228, 24, 16, CORAL_DK)
    cv.circle(300, 222, 27, INK)
    cv.circle(300, 222, 22, GOLD)
    cv.circle(292, 214, 7, GLOW_LT)

    # ---- steam curls (asymmetric S-wisps, soft puffs) ------------------
    steam(cv, (264, 202), (228, 162), (288, 126), (250, 80), 15)
    steam(cv, (340, 202), (374, 166), (324, 134), (360, 94), 12)
    steam(cv, (50, 304), (28, 268), (70, 240), (46, 198), 11)

    # ---- sign label across the belly ----------------------------------
    cv.rrect(132, 296, 336, 122, 28, INK)
    cv.rrect(138, 302, 324, 110, 24, GOLD)
    cv.rrect(144, 308, 312, 98, 20, CREAM)
    draw_text(cv, "THE MIDNIGHT", 300, 313, 4.15, INK)
    draw_text(cv, "TEAPOT", 300, 350, 7.4, CORAL_DK)
    # gold rule between the two lines, clear of the lettering
    cv.rect(214, 345, 172, 3, GOLD)

    # ---- glowing round windows with shelves of teaware -----------------
    for cx in (178, 422):
        cy = 530
        cv.circle(cx, cy, 72, GLOW, 0.16)      # warm halo on the body
        cv.circle(cx, cy, 60, INK)
        cv.circle(cx, cy, 55, GOLD)
        cv.circle(cx, cy, 50, GLOW)
        cv.circle(cx - 10, cy - 14, 36, GLOW_LT, 0.8)
        # shelves + silhouettes
        cv.rect(cx - 42, cy + 2, 84, 5, (122, 66, 30))
        cv.rect(cx - 38, cy + 34, 76, 5, (122, 66, 30))
        mini_teapot(cv, cx - 22, cy - 16, 13, (122, 52, 34))
        mini_cup(cv, cx + 20, cy - 14, 11, (20, 88, 96))
        mini_cup(cv, cx - 24, cy + 18, 10, (20, 88, 96))
        mini_teapot(cv, cx + 18, cy + 16, 12, (122, 52, 34))
        # mullions
        cv.rect(cx - 2.5, cy - 50, 5, 100, TEAL_DOOR)
        cv.circle(cx, cy - 50, 4, GOLD)

    # ---- arched door ---------------------------------------------------
    cv.circle(300, 502, 50, INK)
    cv.rect(250, 502, 100, 140, INK)
    cv.circle(300, 502, 44, GOLD)
    cv.rect(256, 502, 88, 140, GOLD)
    cv.circle(300, 502, 38, TEAL_DOOR)
    cv.rect(262, 502, 76, 140, TEAL_DOOR)
    cv.rect(262, 502, 10, 140, WHITE, 0.08)
    # round door window, glowing
    cv.circle(300, 522, 25, GOLD)
    cv.circle(300, 522, 20, GLOW_LT)
    mini_teapot(cv, 300, 524, 10, (122, 52, 34))
    # panels + knob + OPEN
    cv.rrect(274, 558, 52, 34, 6, (10, 44, 54))
    draw_text(cv, "OPEN", 300, 568, 2.1, GLOW_LT)
    cv.circle(330, 606, 6, GOLD)
    cv.circle(328, 604, 2.2, GLOW_LT)
    cv.rect(256, 636, 88, 7, INK)              # threshold step

    # ---- big number plaque above the door ------------------------------
    cv.circle(300, 452, 37, INK)
    cv.circle(300, 452, 32, GOLD)
    cv.circle(300, 452, 27, CREAM)
    draw_text(cv, "7", 300, 430, 6.4, CORAL_DK)

    # ---- hanging teacup sign by the spout -------------------------------
    cv.thick_line(92, 404, 80, 446, 2.2, INK)
    cv.thick_line(112, 420, 96, 446, 2.2, INK)
    cv.poly([(52, 448), (124, 448), (112, 492), (64, 492)], INK)
    cv.poly([(58, 454), (118, 454), (108, 486), (68, 486)], CREAM)
    cv.arc(122, 468, 13, 15, -1.25, 1.25, 5, INK)
    cv.ellipse(88, 500, 42, 8, INK)
    cv.ellipse(88, 498, 38, 6, GOLD)
    draw_text(cv, "TEA", 86, 461, 2.7, CORAL_DK)

    # ---- potted plants flanking the saucer -----------------------------
    for cx in (104, 496):
        for dx, dy, r, col in ((-22, -34, 20, LEAF_DK), (20, -38, 22, LEAF),
                               (0, -56, 24, LEAF), (-12, -66, 17, LEAF),
                               (16, -64, 16, LEAF_DK)):
            cv.circle(cx + dx, 656 + dy, r, col)
        cv.poly([(cx - 27, 656), (cx + 27, 656), (cx + 19, 700),
                 (cx - 19, 700)], TERRA)
        cv.rect(cx - 30, 648, 60, 13, (160, 76, 44))
        cv.rect(cx - 30, 648, 60, 4, (205, 118, 74))

    # ---- A-frame menu board, front right -------------------------------
    cv.poly([(508, 700), (566, 700), (576, 786), (498, 786)], INK)
    cv.poly([(514, 707), (560, 707), (568, 779), (506, 779)], (24, 66, 74))
    draw_text(cv, "TEA", 537, 716, 3.4, GLOW_LT)
    mini_teapot(cv, 537, 756, 15, CREAM)
    cv.rect(528, 776, 18, 4, GOLD)

    # ---- low steam wisps over the pavement -----------------------------
    for cx, cy, rx in ((150, 742, 66), (330, 772, 84), (452, 736, 52)):
        cv.ellipse(cx, cy, rx, 10, WHITE, 0.10)
        cv.ellipse(cx + 18, cy - 9, rx * 0.6, 8, WHITE, 0.08)


# ------------------------------------------------------------------- PNG ---
def downsample(buf):
    """Average each 2x2 block of the supersampled buffer."""
    out = bytearray(OW * OH * 3)
    for y in range(OH):
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        dst = y * OW * 3
        for x in range(OW):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            o = dst + 3 * x
            out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3] + 2) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1]
                          + buf[i1 + 4] + 2) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2]
                          + buf[i1 + 5] + 2) >> 2
    return bytes(out)


def encode_png(rgb):
    raw = b"".join(b"\x00" + rgb[y * OW * 3:(y + 1) * OW * 3]
                   for y in range(OH))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", OW, OH, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    cv = Canvas()
    draw(cv)
    png = encode_png(downsample(cv.buf))
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as fh:
        fh.write(png)


if __name__ == "__main__":
    main()
