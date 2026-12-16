#!/usr/bin/env python3
"""Snowman on his first beach job: the melting ice cream seller.

Pure-stdlib deterministic renderer. Draws a flat-illustration scene at 2x
supersampling with span-based raster primitives, box-downsamples to
1024x1024 and writes a PNG to /output/entry.png (falling back to a local
output/ folder when /output is not writable, e.g. on a dev machine).
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
W = H = 1024           # final size
CW, CH = W * SS, H * SS

# palette (r, g, b)
NAVY = (38, 52, 84)
SKY_TOP = (84, 196, 240)
SKY_BOT = (196, 240, 252)
SEA_TOP = (24, 168, 196)
SEA_BOT = (64, 205, 205)
SAND_TOP = (252, 226, 160)
SAND_BOT = (246, 198, 118)
SUN = (255, 205, 44)
SUN_CORE = (255, 228, 110)
CLOUD = (255, 255, 255)
SNOW = (250, 253, 255)
SNOW_SHADE = (224, 242, 252)
SNOW_DEEP = (168, 214, 240)
CARROT = (245, 124, 32)
CARROT_D = (214, 92, 22)
COAL = (34, 38, 52)
PINK = (244, 114, 164)
PINK_D = (224, 74, 130)
CREAM = (255, 246, 226)
MINT = (140, 230, 190)
CONE = (222, 160, 84)
CONE_D = (188, 122, 58)
RED = (232, 72, 72)
TEAL = (20, 150, 160)
BROWN = (122, 82, 52)
WOOD = (160, 110, 70)
STRAW = (250, 214, 120)
STRAW_D = (232, 184, 84)
PUDDLE = (170, 224, 248)
PUDDLE_HI = (220, 244, 255)
SWEAT = (96, 200, 245)
CHEEK = (252, 170, 170)
APRON = (255, 252, 246)
APRON_TRIM = (244, 114, 164)


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= CH:
            return
        x0 = max(0, int(x0))
        x1 = min(CW - 1, int(x1))
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(color) * n

    def gradient(self, y0, y1, c0, c1):
        """Vertical gradient band, coordinates in final-image space."""
        ya, yb = int(y0 * SS), int(y1 * SS)
        for y in range(max(0, ya), min(CH, yb)):
            t = (y - ya) / max(1, (yb - ya))
            c = tuple(int(c0[k] + (c1[k] - c0[k]) * t) for k in range(3))
            self._span(y, 0, CW - 1, c)

    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self._span(y, x0 * SS, x1 * SS - 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(y, cx - dx, cx + dx, color)

    def ellipse_outlined(self, cx, cy, rx, ry, color, outline=NAVY, w=5):
        self.ellipse(cx, cy, rx + w, ry + w, outline)
        self.ellipse(cx, cy, rx, ry, color)

    def polygon(self, pts, color):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, xs[i], xs[i + 1], color)

    def polygon_outlined(self, pts, color, outline=NAVY, w=5):
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        big = []
        for x, y in pts:
            dx, dy = x - cx, y - cy
            d = math.hypot(dx, dy) or 1.0
            big.append((x + dx / d * w, y + dy / d * w))
        self.polygon(big, outline)
        self.polygon(pts, color)

    def capsule(self, x1, y1, x2, y2, width, color):
        """Thick line with round caps, as an approximated polygon."""
        r = width / 2.0
        ang = math.atan2(y2 - y1, x2 - x1)
        pts = []
        for i in range(9):  # cap around (x2, y2)
            a = ang - math.pi / 2 + i * math.pi / 8
            pts.append((x2 + r * math.cos(a), y2 + r * math.sin(a)))
        for i in range(9):  # cap around (x1, y1)
            a = ang + math.pi / 2 + i * math.pi / 8
            pts.append((x1 + r * math.cos(a), y1 + r * math.sin(a)))
        self.polygon(pts, color)

    def stroke_path(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                         width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, steps=40):
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
                cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.stroke_path(pts, width, color)

    def droplet(self, cx, cy, r, color=SWEAT, outline=True):
        """Teardrop: circle with a tapered top."""
        if outline:
            self.polygon_outlined(
                [(cx, cy - r * 1.9), (cx + r * 0.95, cy + r * 0.35),
                 (cx - r * 0.95, cy + r * 0.35)], color, NAVY, 3)
            self.ellipse_outlined(cx, cy + r * 0.25, r * 0.92, r * 0.92,
                                  color, NAVY, 3)
            self.ellipse(cx, cy + r * 0.25, r * 0.92, r * 0.92, color)
        else:
            self.ellipse(cx, cy, r, r, color)
        self.ellipse(cx - r * 0.3, cy, r * 0.22, r * 0.34, (235, 250, 255))


def speckle(cv, seed, count, y0, y1, color, rmax=3.2):
    """Deterministic sand speckles (LCG, no random module state)."""
    s = seed
    for _ in range(count):
        s = (s * 1103515245 + 12345) & 0x7FFFFFFF
        x = (s % 10000) / 10000 * W
        s = (s * 1103515245 + 12345) & 0x7FFFFFFF
        y = y0 + (s % 10000) / 10000 * (y1 - y0)
        s = (s * 1103515245 + 12345) & 0x7FFFFFFF
        r = 1.2 + (s % 100) / 100 * rmax
        cv.ellipse(x, y, r, r * 0.6, color)


def draw_background(cv):
    cv.gradient(0, 430, SKY_TOP, SKY_BOT)
    cv.gradient(420, 650, SEA_TOP, SEA_BOT)
    cv.gradient(630, 1024, SAND_TOP, SAND_BOT)

    # blazing sun, top right, with triangular rays
    sx, sy = 858, 152
    for i in range(12):
        a = i * math.pi / 6 + 0.13
        spread = 0.10
        r0, r1 = 118, 168 if i % 2 == 0 else 146
        cv.polygon([(sx + r0 * math.cos(a - spread), sy + r0 * math.sin(a - spread)),
                    (sx + r1 * math.cos(a), sy + r1 * math.sin(a)),
                    (sx + r0 * math.cos(a + spread), sy + r0 * math.sin(a + spread))],
                   SUN)
    cv.ellipse_outlined(sx, sy, 104, 104, SUN, NAVY, 5)
    cv.ellipse(sx, sy, 84, 84, SUN_CORE)
    # sun's smug grin: it knows exactly what it is doing
    cv.ellipse(sx - 34, sy - 14, 9, 13, NAVY)
    cv.ellipse(sx + 34, sy - 14, 9, 13, NAVY)
    cv.arc(sx, sy + 6, 42, 34, math.radians(18), math.radians(162), 8, NAVY)

    # clouds
    for cx, cy, s in [(170, 120, 1.0), (470, 80, 0.72), (660, 190, 0.55)]:
        for dx, dy, rx, ry in [(-70, 14, 62, 34), (0, -12, 78, 46),
                               (72, 14, 60, 32), (0, 20, 96, 34)]:
            cv.ellipse(cx + dx * s, cy + dy * s, rx * s, ry * s, CLOUD)

    # seagulls
    for gx, gy, s in [(300, 215, 1.0), (395, 262, 0.7), (120, 300, 0.8)]:
        cv.arc(gx - 26 * s, gy, 28 * s, 20 * s, math.radians(200),
               math.radians(340), 6, NAVY)
        cv.arc(gx + 26 * s, gy, 28 * s, 20 * s, math.radians(200),
               math.radians(340), 6, NAVY)

    # sea sparkle + foam waves
    for i, (wx, wy, wl) in enumerate([
            (90, 478, 120), (330, 452, 90), (560, 486, 130), (820, 458, 110),
            (180, 545, 150), (700, 548, 140), (430, 585, 110), (60, 600, 130),
            (880, 596, 120)]):
        pts = [(wx + j * wl / 12, wy + 7 * math.sin(j * 1.5 + i))
               for j in range(13)]
        cv.stroke_path(pts, 7, (235, 252, 255))
    # shoreline foam
    pts = [(j * 64, 640 + 10 * math.sin(j * 1.1)) for j in range(17)]
    cv.stroke_path(pts, 16, (255, 255, 255))
    pts = [(j * 64, 668 + 9 * math.sin(j * 1.3 + 2)) for j in range(17)]
    cv.stroke_path(pts, 10, (255, 248, 225))

    speckle(cv, 1234567, 260, 680, 1010, (232, 182, 104))
    speckle(cv, 987654, 140, 690, 1010, (255, 240, 200))


def draw_cart(cv):
    """Ice-cream cart on the left: striped awning, tubs, big wheels."""
    # shadow
    cv.ellipse(238, 902, 215, 34, (238, 190, 110))
    # push handle
    cv.capsule(78, 700, 34, 640, 13, NAVY)
    cv.capsule(78, 700, 34, 640, 7, WOOD)
    # body
    cv.polygon_outlined([(84, 648), (392, 648), (372, 856), (104, 856)],
                        CREAM, NAVY, 5)
    # pink stripes on the body
    for i in range(4):
        x = 128 + i * 68
        cv.polygon([(x, 656), (x + 30, 656), (x + 24, 848), (x - 4, 848)], PINK)
    cv.polygon([(84, 648), (392, 648), (390, 676), (86, 676)], PINK_D)
    # sign panel with a painted cone icon (no text)
    cv.polygon_outlined([(178, 700), (300, 700), (296, 812), (182, 812)],
                        (255, 255, 255), NAVY, 4)
    cv.polygon_outlined([(216, 756), (262, 756), (239, 800)], CONE, NAVY, 3)
    cv.capsule(222, 766, 252, 778, 4, CONE_D)
    cv.capsule(256, 766, 228, 778, 4, CONE_D)
    cv.ellipse_outlined(239, 738, 30, 28, PINK, NAVY, 3)
    cv.ellipse(228, 728, 10, 8, (255, 190, 215))
    cv.ellipse_outlined(239, 706, 11, 11, RED, NAVY, 3)
    # counter + tubs of ice cream
    cv.polygon_outlined([(70, 616), (406, 616), (392, 652), (84, 652)],
                        WOOD, NAVY, 5)
    for cx, col in [(140, PINK), (238, MINT), (336, CREAM)]:
        cv.polygon_outlined([(cx - 44, 580), (cx + 44, 580), (cx + 36, 620),
                              (cx - 36, 620)], (225, 235, 245), NAVY, 4)
        cv.ellipse_outlined(cx, 578, 46, 20, col, NAVY, 4)
        cv.ellipse(cx - 14, 570, 14, 7, (255, 255, 255))
    # awning poles + striped scalloped canopy
    cv.capsule(104, 620, 104, 452, 11, NAVY)
    cv.capsule(372, 620, 372, 452, 11, NAVY)
    canopy = [(52, 470), (92, 392), (384, 392), (424, 470)]
    cv.polygon_outlined(canopy, CREAM, NAVY, 5)
    for i in range(5):
        x0 = 92 + i * 58.4
        cv.polygon([(x0, 392), (x0 + 29, 392), (x0 + 44, 470), (x0 + 8, 470)],
                   PINK)
    # scalloped edge
    for i in range(7):
        cx = 80 + i * 52.5
        col = PINK if i % 2 == 0 else CREAM
        cv.ellipse_outlined(cx, 472, 27, 20, col, NAVY, 4)
    cv.ellipse(238, 384, 16, 14, RED)
    cv.ellipse_outlined(238, 384, 16, 14, RED, NAVY, 3)
    # wheels
    for cx in (150, 330):
        cv.ellipse_outlined(cx, 878, 40, 40, NAVY, NAVY, 3)
        cv.ellipse(cx, 878, 27, 27, (240, 244, 250))
        for a in range(0, 360, 60):
            cv.capsule(cx, 878, cx + 25 * math.cos(math.radians(a)),
                       878 + 25 * math.sin(math.radians(a)), 6, NAVY)
        cv.ellipse_outlined(cx, 878, 10, 10, RED, NAVY, 3)
    cv.capsule(190, 856, 290, 856, 10, NAVY)


def draw_cone(cv, cx, cy, s=1.0, tilt=0.0):
    """A melting triple-scoop cone held up for a customer."""
    def rot(x, y):
        c, sn = math.cos(tilt), math.sin(tilt)
        return (cx + (x * c - y * sn) * s, cy + (x * sn + y * c) * s)
    # cone
    cv.polygon_outlined([rot(-42, 30), rot(42, 30), rot(0, 150)], CONE, NAVY, 4)
    for i in range(3):
        y = 58 + i * 30
        wdt = 36 - i * 11
        a, b = rot(-wdt, y), rot(wdt, y + 16)
        cv.capsule(a[0], a[1], b[0], b[1], 5, CONE_D)
        a, b = rot(wdt, y), rot(-wdt, y + 16)
        cv.capsule(a[0], a[1], b[0], b[1], 5, CONE_D)
    # scoops (bottom to top), each slumping a little
    for dx, dy, r, col, hi in [(0, 18, 52, MINT, (205, 250, 225)),
                               (-6, -44, 47, CREAM, (255, 255, 255)),
                               (4, -102, 42, PINK, (255, 190, 215))]:
        p = rot(dx, dy)
        cv.ellipse_outlined(p[0], p[1], r * s, r * 0.92 * s, col, NAVY, 4)
        q = rot(dx - r * 0.35, dy - r * 0.35)
        cv.ellipse(q[0], q[1], r * 0.32 * s, r * 0.22 * s, hi)
    # melt drips running down the scoops
    for dx, dy, ln, col in [(-38, -70, 52, PINK), (40, -58, 40, PINK),
                            (-44, -14, 44, CREAM), (46, 2, 34, MINT)]:
        a = rot(dx, dy)
        b = rot(dx, dy + ln)
        cv.capsule(a[0], a[1], b[0], b[1], 13 * s, col)
        cv.ellipse(b[0], b[1], 8 * s, 10 * s, col)
    # cherry on top, sliding off
    p = rot(30, -140)
    cv.ellipse_outlined(p[0], p[1], 15 * s, 15 * s, RED, NAVY, 3)
    q = rot(24, -146)
    cv.ellipse(q[0], q[1], 5 * s, 4 * s, (255, 190, 190))
    a, b = rot(34, -152), rot(52, -172)
    cv.capsule(a[0], a[1], b[0], b[1], 5, BROWN)


def draw_snowman(cv):
    cx = 636  # hero centre x
    # ---- puddle he is standing in (and becoming) ----
    cv.ellipse(cx + 6, 928, 268, 52, PUDDLE)
    cv.ellipse(cx - 190, 912, 90, 30, PUDDLE)
    cv.ellipse(cx + 205, 916, 96, 32, PUDDLE)
    cv.ellipse_outlined(cx + 6, 924, 262, 48, PUDDLE, NAVY, 4)
    cv.ellipse(cx + 6, 922, 240, 40, PUDDLE_HI)
    cv.ellipse(cx - 120, 916, 70, 13, (255, 255, 255))
    cv.ellipse(cx + 150, 930, 56, 10, (255, 255, 255))
    # ripple rings
    cv.arc(cx - 150, 928, 46, 12, math.radians(10), math.radians(170), 5,
           SWEAT)
    cv.arc(cx + 185, 922, 38, 10, math.radians(10), math.radians(170), 5,
           SWEAT)

    # ---- left arm: waving bravely at customers (behind body) ----
    cv.capsule(cx - 150, 612, cx - 238, 438, 17, NAVY)
    cv.capsule(cx - 150, 612, cx - 238, 438, 10, BROWN)
    for a in (-0.9, -0.35, 0.25):  # twig fingers
        cv.capsule(cx - 238, 438, cx - 238 + 44 * math.sin(a),
                   438 - 44 * math.cos(a), 8, BROWN)

    # ---- body: three balls, the bottom one slumping sideways ----
    # bottom ball, flattened and leaning, with a melt skirt
    cv.ellipse_outlined(cx + 14, 806, 196, 128, SNOW, NAVY, 6)
    cv.ellipse(cx - 110, 884, 62, 28, SNOW_SHADE)
    cv.ellipse(cx + 96, 770, 96, 66, (255, 255, 255))
    # drips off the bottom ball into the puddle
    for dx, ln in [(-178, 40), (188, 34)]:
        cv.capsule(cx + dx, 852, cx + dx, 852 + ln, 17, PUDDLE_HI)
        cv.ellipse(cx + dx, 852 + ln, 11, 13, PUDDLE_HI)
    # middle ball
    cv.ellipse_outlined(cx - 4, 612, 158, 138, SNOW, NAVY, 6)
    cv.ellipse(cx - 96, 676, 56, 40, SNOW_SHADE)
    cv.ellipse(cx + 62, 556, 76, 54, (255, 255, 255))

    # ---- apron (he is on the clock, after all) ----
    cv.polygon_outlined([(cx - 96, 560), (cx + 92, 560), (cx + 118, 748),
                          (cx - 122, 748)], APRON, NAVY, 5)
    cv.polygon([(cx - 96, 560), (cx + 92, 560), (cx + 98, 592),
                (cx - 102, 592)], APRON_TRIM)
    # apron pocket with a spare cone peeking out
    cv.polygon_outlined([(cx - 46, 668), (cx + 46, 668), (cx + 38, 736),
                          (cx - 38, 736)], (255, 240, 246), NAVY, 4)
    cv.polygon_outlined([(cx - 16, 668), (cx + 16, 668), (cx, 700)], CONE,
                        NAVY, 3)
    cv.ellipse_outlined(cx, 656, 20, 17, MINT, NAVY, 3)
    cv.capsule(cx - 78, 562, cx - 40, 516, 11, APRON_TRIM)
    cv.capsule(cx + 74, 562, cx + 28, 516, 11, APRON_TRIM)
    for dx in (-64, 64):
        cv.polygon([(cx + dx - 9, 596), (cx + dx + 9, 596),
                    (cx + dx + 14, 744), (cx + dx - 14, 744)],
                   (255, 228, 238))
    badge = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = 21 if i % 2 == 0 else 9
        badge.append((cx + 82 + r * math.cos(a), 622 + r * math.sin(a)))
    cv.polygon_outlined(badge, SUN, NAVY, 3)
    # waist ties
    cv.capsule(cx - 108, 640, cx - 158, 668, 12, APRON_TRIM)
    cv.capsule(cx + 104, 640, cx + 152, 664, 12, APRON_TRIM)
    # coal buttons peeking above the apron
    cv.ellipse(cx - 2, 524, 13, 13, COAL)
    cv.ellipse(cx - 2, 524, 5, 5, (120, 130, 150))

    # ---- right arm: presenting the cone, melting as he serves ----
    cv.capsule(cx + 138, 596, cx + 246, 552, 17, NAVY)
    cv.capsule(cx + 138, 596, cx + 246, 552, 10, BROWN)
    for a in (-0.5, 0.1, 0.7):
        cv.capsule(cx + 246, 552, cx + 246 + 38 * math.cos(a),
                   552 + 38 * math.sin(a) - 10, 8, BROWN)
    draw_cone(cv, cx + 262, 452, 0.92, tilt=0.10)
    # a drip falling from his serving hand
    cv.droplet(cx + 262, 636, 14)
    cv.droplet(cx + 238, 618, 11)
    cv.droplet(cx + 300, 648, 10)

    # ---- head, tilting toward the sun, one cheek sliding down ----
    hx, hy = cx - 6, 392
    cv.ellipse_outlined(hx, hy, 138, 128, SNOW, NAVY, 6)
    cv.ellipse(hx + 52, hy - 56, 62, 44, (255, 255, 255))
    # slumping cheek blob on the sun side
    cv.ellipse_outlined(hx + 116, hy + 78, 30, 48, SNOW, NAVY, 5)
    cv.ellipse(hx + 116, hy + 78, 25, 43, SNOW)
    cv.capsule(hx + 118, hy + 118, hx + 118, hy + 160, 16, SNOW)
    cv.ellipse(hx + 118, hy + 164, 11, 14, SNOW)
    # chin drip
    cv.capsule(hx - 30, hy + 118, hx - 30, hy + 162, 15, SNOW)
    cv.ellipse(hx - 30, hy + 166, 10, 13, SNOW)

    # straw boater hat, tipped at a jaunty (desperate) angle
    tilt = -0.16
    def hrot(x, y):
        c, sn = math.cos(tilt), math.sin(tilt)
        return (hx + 6 + x * c - y * sn, hy - 108 + x * sn + y * c)
    brim = [hrot(-128, 0), hrot(-90, -26), hrot(90, -26), hrot(128, 0),
            hrot(90, 22), hrot(-90, 22)]
    cv.polygon_outlined(brim, STRAW, NAVY, 5)
    crown = [hrot(-76, -14), hrot(-70, -84), hrot(70, -84), hrot(76, -14)]
    cv.polygon_outlined(crown, STRAW, NAVY, 5)
    band = [hrot(-74, -40), hrot(74, -40), hrot(76, -14), hrot(-76, -14)]
    cv.polygon(band, PINK_D)
    top = hrot(0, -84)
    cv.ellipse(top[0], top[1], 70, 15, STRAW_D)
    # a melt drip off the hat brim
    d = hrot(122, 6)
    cv.capsule(d[0], d[1], d[0], d[1] + 40, 13, SNOW)
    cv.ellipse(d[0], d[1] + 44, 9, 12, SNOW)

    # ---- face: brave grin, eyes flicking up at the sun ----
    # rosy cheeks
    cv.ellipse(hx - 84, hy + 44, 26, 17, CHEEK)
    cv.ellipse(hx + 78, hy + 48, 24, 16, CHEEK)
    # eyes (looking up-right, at the culprit)
    for ex in (hx - 46, hx + 40):
        cv.ellipse_outlined(ex, hy - 26, 17, 21, (255, 255, 255), NAVY, 4)
        cv.ellipse(ex + 6, hy - 34, 8, 10, COAL)
        cv.ellipse(ex + 9, hy - 38, 3, 4, (255, 255, 255))
    # raised, worried-but-cheerful brows
    cv.arc(hx - 46, hy - 58, 24, 14, math.radians(195), math.radians(335),
           7, NAVY)
    cv.arc(hx + 40, hy - 60, 24, 14, math.radians(205), math.radians(345),
           7, NAVY)
    # carrot nose, drooping in the heat
    cv.polygon_outlined([(hx - 6, hy + 2), (hx + 118, hy + 34),
                          (hx - 2, hy + 30)], CARROT, NAVY, 4)
    cv.capsule(hx + 34, hy + 12, hx + 40, hy + 28, 5, CARROT_D)
    cv.capsule(hx + 66, hy + 20, hx + 70, hy + 32, 5, CARROT_D)
    # the brave grin: wide smile with gritted teeth
    cv.arc(hx - 8, hy + 34, 58, 44, math.radians(15), math.radians(160),
           9, NAVY)
    cv.polygon([(hx - 46, hy + 54), (hx + 32, hy + 58), (hx + 20, hy + 76),
                (hx - 30, hy + 74)], (255, 255, 255))
    cv.capsule(hx - 12, hy + 56, hx - 12, hy + 75, 4, NAVY)
    cv.capsule(hx + 12, hy + 57, hx + 10, hy + 76, 4, NAVY)
    cv.arc(hx - 8, hy + 34, 58, 44, math.radians(15), math.radians(160),
           6, NAVY)

    # bow tie at the neck
    bx, by = hx - 2, hy + 132
    cv.polygon_outlined([(bx, by), (bx - 52, by - 24), (bx - 52, by + 24)],
                        RED, NAVY, 4)
    cv.polygon_outlined([(bx, by), (bx + 52, by - 24), (bx + 52, by + 24)],
                        RED, NAVY, 4)
    cv.ellipse_outlined(bx, by, 14, 14, (200, 48, 48), NAVY, 4)

    # sweat drops flying off
    cv.droplet(hx - 158, hy - 52, 15)
    cv.droplet(hx - 186, hy + 30, 12)
    cv.droplet(hx + 168, hy - 96, 13)
    cv.droplet(cx - 196, 560, 12)
    # heat shimmer lines beside his head
    for dx in (-176, 182):
        pts = [(hx + dx + 9 * math.sin(j * 1.4), hy + 70 - j * 26)
               for j in range(6)]
        cv.stroke_path(pts, 7, (245, 150, 60))


def draw_foreground(cv):
    # beach towel + bucket, bottom-left foreground
    cv.polygon_outlined([(56, 946), (300, 926), (348, 992), (96, 1012)],
                        TEAL, NAVY, 4)
    for i in range(3):
        x = 110 + i * 66
        cv.polygon([(x, 940 - i * 4), (x + 26, 938 - i * 4),
                    (x + 52, 1000 - i * 4), (x + 26, 1002 - i * 4)],
                   (255, 255, 255))
    # bucket with a tiny snowball stash (emergency rations)
    cv.polygon_outlined([(352, 918), (430, 918), (418, 992), (364, 992)],
                        RED, NAVY, 4)
    cv.arc(391, 918, 39, 30, math.radians(180), math.radians(360), 6, NAVY)
    cv.ellipse_outlined(391, 900, 36, 26, SNOW, NAVY, 4)
    cv.ellipse(376, 890, 13, 8, (255, 255, 255))
    # starfish + shells on the right
    sx, sy = 950, 952
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = 44 if i % 2 == 0 else 19
        pts.append((sx + r * math.cos(a), sy + r * math.sin(a)))
    cv.polygon_outlined(pts, (250, 150, 90), NAVY, 4)
    cv.ellipse(sx, sy, 8, 8, (232, 110, 60))
    for dx, dy in [(-22, -8), (20, -10), (0, 22), (-16, 16), (18, 14)]:
        cv.ellipse(sx + dx, sy + dy, 4, 4, (232, 110, 60))
    cv.ellipse_outlined(884, 892, 24, 17, (255, 214, 224), NAVY, 3)
    for a in (-0.7, -0.25, 0.25, 0.7):
        cv.capsule(884, 904, 884 + 20 * math.sin(a), 892 - 12 * math.cos(a),
                   3, PINK_D)


def render():
    cv = Canvas()
    draw_background(cv)
    draw_cart(cv)
    draw_snowman(cv)
    draw_foreground(cv)
    # box downsample SSxSS -> final
    out = bytearray(W * H * 3)
    px = cv.px
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * CW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += px[i]
                    g += px[i + 1]
                    b += px[i + 2]
            o = (y * W + x) * 3
            n = SS * SS
            out[o] = r // n
            out[o + 1] = g // n
            out[o + 2] = b // n
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    rgb = render()
    env_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    candidates = []
    if env_dir:
        candidates.append(os.path.join(env_dir, "entry.png"))
    candidates.append("/output/entry.png")
    candidates.append(os.path.join("output", "entry.png"))
    last_err = None
    for path in candidates:
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            size = write_png(path, rgb)
            print(f"wrote {path} ({size} bytes, {W}x{H})")
            return
        except OSError as e:
            last_err = e
    raise SystemExit(f"could not write entry.png: {last_err}")


if __name__ == "__main__":
    main()
