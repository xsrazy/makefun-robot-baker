#!/usr/bin/env python3
"""My Perfect Imperfection.

A friendly little kitchen robot proudly presents a lopsided sourdough loaf.
Pure standard library: a small supersampled rasterizer (ellipses, rounded
rectangles, polygons, capsules, gradients) plus a zlib PNG encoder.
Deterministic: no randomness beyond a fixed seed for flour specks.
Writes /output/entry.png (1024x1024) unless ENTRY_OUT overrides the path.
"""

import math
import os
import random
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor, downsampled with a box filter at the end

# Palette
CREAM = (255, 248, 229)
CREAM_SHADE = (238, 223, 196)
TEAL = (105, 182, 166)
TEAL_DARK = (40, 106, 101)
SCREEN = (38, 60, 60)
EYE = (214, 255, 232)
BLUSH = (237, 158, 134)
OUTLINE = (55, 74, 73)
BREAD_HI = (245, 187, 98)
BREAD_MID = (211, 138, 56)
BREAD_LOW = (153, 80, 32)
BREAD_EDGE = (135, 69, 31)
CUT = (255, 224, 162)
CUT_SHADE = (247, 208, 146)
FLOUR = (255, 240, 206)
FLOUR_BRIGHT = (255, 253, 241)
BG_TOP = (255, 240, 203)
BG_LOW = (227, 188, 141)
WOOD = (185, 133, 96)
WOOD_DARK = (150, 102, 68)
SHADOW = (98, 67, 47)
WHITE = (255, 255, 255)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


class Canvas:
    def __init__(self):
        self.w = W * SS
        self.h = H * SS
        self.px = bytearray(self.w * self.h * 3)

    def blend(self, x, y, color, alpha=1.0):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 0.999:
                self.px[i], self.px[i + 1], self.px[i + 2] = color
            elif alpha > 0.0:
                inv = 1.0 - alpha
                self.px[i] = int(color[0] * alpha + self.px[i] * inv)
                self.px[i + 1] = int(color[1] * alpha + self.px[i + 1] * inv)
                self.px[i + 2] = int(color[2] * alpha + self.px[i + 2] * inv)

    def _bbox(self, x0, y0, x1, y1):
        return (max(0, int(math.floor(x0 * SS))), max(0, int(math.floor(y0 * SS))),
                min(self.w - 1, int(math.ceil(x1 * SS))),
                min(self.h - 1, int(math.ceil(y1 * SS))))

    def fill_background(self):
        # Warm radial glow behind the head over a soft vertical falloff.
        cx, cy = 512 * SS, 330 * SS
        for y in range(self.h):
            t = y / self.h
            base = lerp(BG_TOP, BG_LOW, t * 0.85)
            row = y * self.w * 3
            for x in range(self.w):
                d = math.hypot(x - cx, y - cy) / (760 * SS)
                glow = max(0.0, 1.0 - d) ** 2
                c = lerp(base, (255, 250, 228), glow * 0.75)
                i = row + x * 3
                self.px[i], self.px[i + 1], self.px[i + 2] = c

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, outline=None, ow=6):
        x0, y0, x1, y1 = self._bbox(cx - rx - ow, cy - ry - ow,
                                    cx + rx + ow, cy + ry + ow)
        for y in range(y0, y1 + 1):
            py = (y + 0.5) / SS
            for x in range(x0, x1 + 1):
                px = (x + 0.5) / SS
                q = ((px - cx) / rx) ** 2 + ((py - cy) / ry) ** 2
                if q <= 1.0:
                    self.blend(x, y, color, alpha)
                elif outline is not None:
                    qo = ((px - cx) / (rx + ow)) ** 2 + ((py - cy) / (ry + ow)) ** 2
                    if qo <= 1.0:
                        self.blend(x, y, outline, alpha)

    def rrect(self, x0, y0, x1, y1, r, color, alpha=1.0, outline=None, ow=6,
              grad_to=None):
        bx0, by0, bx1, by1 = self._bbox(x0 - ow, y0 - ow, x1 + ow, y1 + ow)
        ccx, ccy = (x0 + x1) / 2, (y0 + y1) / 2
        hx, hy = (x1 - x0) / 2, (y1 - y0) / 2
        for y in range(by0, by1 + 1):
            py = (y + 0.5) / SS
            for x in range(bx0, bx1 + 1):
                px = (x + 0.5) / SS
                qx = abs(px - ccx) - (hx - r)
                qy = abs(py - ccy) - (hy - r)
                sdf = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r
                if sdf <= 0:
                    c = color
                    if grad_to is not None:
                        c = lerp(color, grad_to, (py - y0) / max(1.0, y1 - y0))
                    self.blend(x, y, c, alpha)
                elif outline is not None and sdf <= ow:
                    self.blend(x, y, outline, alpha)

    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        bx0, by0, bx1, by1 = self._bbox(x0, y0, x1, y1)
        for y in range(by0, by1 + 1):
            for x in range(bx0, bx1 + 1):
                self.blend(x, y, color, alpha)


    def polygon(self, pts, color, alpha=1.0, grad=None):
        """Scanline polygon fill. grad=(top_color, mid_color, low_color, y0, y1)."""
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        bx0, by0, bx1, by1 = self._bbox(min(xs), min(ys), max(xs), max(ys))
        n = len(pts)
        for y in range(by0, by1 + 1):
            py = (y + 0.5) / SS
            nodes = []
            for i in range(n):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % n]
                if (ay <= py < by) or (by <= py < ay):
                    nodes.append(ax + (py - ay) * (bx - ax) / (by - ay))
            nodes.sort()
            c = color
            if grad is not None:
                top, mid, low, gy0, gy1 = grad
                t = min(1.0, max(0.0, (py - gy0) / (gy1 - gy0)))
                c = lerp(top, mid, t / 0.68) if t < 0.68 else lerp(mid, low, (t - 0.68) / 0.32)
            for k in range(0, len(nodes) - 1, 2):
                sx = max(bx0, int(math.ceil(nodes[k] * SS - 0.5)))
                ex = min(bx1, int(math.floor(nodes[k + 1] * SS - 0.5)))
                for x in range(sx, ex + 1):
                    self.blend(x, y, c, alpha)

    def capsule(self, p1, p2, width, color, alpha=1.0):
        r = width / 2
        bx0, by0, bx1, by1 = self._bbox(min(p1[0], p2[0]) - r, min(p1[1], p2[1]) - r,
                                        max(p1[0], p2[0]) + r, max(p1[1], p2[1]) + r)
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        length2 = dx * dx + dy * dy or 1.0
        for y in range(by0, by1 + 1):
            py = (y + 0.5) / SS
            for x in range(bx0, bx1 + 1):
                px = (x + 0.5) / SS
                t = max(0.0, min(1.0, ((px - p1[0]) * dx + (py - p1[1]) * dy) / length2))
                if math.hypot(px - (p1[0] + t * dx), py - (p1[1] + t * dy)) <= r:
                    self.blend(x, y, color, alpha)

    def polyline(self, pts, width, color, alpha=1.0, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for a, b in zip(seq, seq[1:]):
            self.capsule(a, b, width, color, alpha)


def bezier(p0, p1, p2, p3, steps=40):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return pts



def draw_table(cv):
    # Simple horizontal wooden tabletop from y=839 to the bottom edge.
    for y in range(839, 1024):
        t = (y - 839) / 185
        cv.rect(0, y, 1024, y + 1, lerp((203, 156, 112), WOOD_DARK, t))
    cv.rect(0, 839, 1024, 847, (222, 178, 130))
    cv.capsule((0, 847), (1024, 847), 5, (120, 80, 52), alpha=0.55)
    rng = random.Random(7101)
    for gy in (884, 928, 972):
        cv.capsule((0, gy), (1024, gy), 3, WOOD_DARK, alpha=0.35)
    for _ in range(46):  # short grain strokes, kept subtle
        gx = rng.uniform(10, 960)
        gy = rng.uniform(858, 1012)
        cv.capsule((gx, gy), (gx + rng.uniform(28, 74), gy), 2.4,
                   WOOD_DARK, alpha=rng.uniform(0.10, 0.22))
    # Soft contact shadow centred under the robot.
    for i, (rx, ry, a) in enumerate(((300, 34, 0.16), (262, 29, 0.20), (218, 24, 0.22))):
        cv.ellipse(510, 858, rx, ry, SHADOW, alpha=a)


def draw_legs_and_shoes(cv):
    for lx in (395, 551):  # 78-wide legs
        cv.rrect(lx, 720, lx + 78, 822, 30, TEAL, outline=OUTLINE, ow=6,
                 grad_to=TEAL_DARK)
    for sx in (355, 537):  # 132x58 shoes, symmetric, bottoms at 853
        cv.rrect(sx, 795, sx + 132, 853, 27, CREAM, outline=OUTLINE, ow=6,
                 grad_to=CREAM_SHADE)
        cv.capsule((sx + 14, 834), (sx + 118, 834), 7, TEAL, alpha=0.85)


def draw_body(cv):
    cv.rrect(342, 463, 682, 769, 86, CREAM, outline=OUTLINE, ow=6,
             grad_to=CREAM_SHADE)
    # Teal side shading so the cream body reads as a rounded volume.
    cv.ellipse(372, 630, 34, 128, TEAL, alpha=0.20)
    cv.ellipse(652, 630, 34, 128, TEAL, alpha=0.20)
    # Apron chest panel, 254x183; its lower half shows below the loaf.
    cv.rrect(385, 580, 639, 763, 44, TEAL, outline=TEAL_DARK, ow=5,
             grad_to=TEAL_DARK)
    cv.rrect(413, 692, 611, 748, 24, CREAM, alpha=0.92)  # apron pocket band
    cv.capsule((413, 692), (611, 692), 5, TEAL_DARK, alpha=0.7)
    for bx in (462, 512, 562):  # apron buttons peeking under the bread
        cv.ellipse(bx, 672, 9, 9, CREAM, outline=TEAL_DARK, ow=3)


def draw_head(cv):
    # Neck first, then ear modules, then the head shell over their roots.
    cv.rrect(475, 428, 549, 504, 18, TEAL, outline=OUTLINE, ow=6,
             grad_to=TEAL_DARK)
    for ex in (259, 708):  # 57x112 ear modules
        cv.rrect(ex, 210, ex + 57, 322, 27, TEAL, outline=OUTLINE, ow=6,
                 grad_to=TEAL_DARK)
        cv.ellipse(ex + 28, 266, 13, 24, CREAM, alpha=0.9)
    cv.rrect(316, 143, 708, 435, 96, CREAM, outline=OUTLINE, ow=6,
             grad_to=CREAM_SHADE)
    # Warm key light from the upper left, kept inside the shell.
    cv.ellipse(438, 192, 112, 34, WHITE, alpha=0.28)
    # Face screen, 320x201.
    cv.rrect(352, 180, 672, 381, 62, SCREEN, outline=TEAL_DARK, ow=5)
    cv.ellipse(455, 216, 118, 26, (120, 180, 170), alpha=0.10)


def draw_face(cv):
    for cx in (439, 585):  # big oval eyes looking straight at the viewer
        cv.ellipse(cx, 270, 26, 35, EYE)
        cv.ellipse(cx + 9, 254, 7, 7, WHITE)
        cv.ellipse(cx - 8, 288, 4, 4, WHITE, alpha=0.75)
    for cx in (398, 626):  # blush cheeks, 44x20
        cv.ellipse(cx, 322, 22, 10, BLUSH, alpha=0.85)
    # Wide open smile, about 70 wide and 30 tall.
    mouth = []
    for i in range(25):
        t = i / 24
        ang = math.pi * t
        mouth.append((512 - 35 * math.cos(ang), 318 + 30 * math.sin(ang)))
    mouth.append((547, 318))
    mouth.append((477, 318))
    cv.polygon(mouth, (255, 214, 190))
    tongue = [(512 - 20 * math.cos(math.pi * i / 16),
               334 + 12 * math.sin(math.pi * i / 16)) for i in range(17)]
    tongue += [(532, 334), (492, 334)]
    cv.polygon(tongue, BLUSH)
    cv.polyline(mouth[:25], 6, EYE)


def draw_arms(cv):
    """Thick arms: elbows bow outward, forearms curve in under the loaf."""
    left = (bezier((362, 528), (300, 540), (278, 596), (300, 646)) +
            bezier((300, 646), (318, 672), (342, 670), (362, 658))[1:])
    right = (bezier((662, 528), (724, 540), (746, 596), (724, 646)) +
             bezier((724, 646), (708, 674), (698, 672), (686, 664))[1:])
    # Teal arms read clearly against the cream body and the warm backdrop.
    for arm in (left, right):
        cv.polyline(arm, 58, OUTLINE)
        cv.polyline(arm, 46, TEAL)
    cv.polyline([(x, y + 13) for x, y in left[18:]], 16, TEAL_DARK, alpha=0.55)
    cv.polyline([(x, y + 13) for x, y in right[18:]], 16, TEAL_DARK, alpha=0.55)
    cv.polyline([(x, y - 12) for x, y in left[:26]], 13, (160, 216, 201), alpha=0.6)
    cv.polyline([(x, y - 12) for x, y in right[:26]], 13, (160, 216, 201), alpha=0.6)


# Fuller mid/right body: the top line sags gently (no drumstick taper),
# the right end droops lower but stays a full round bulge, base stays flat.
BREAD_ANCHORS = [(318, 635), (320, 525), (385, 462), (485, 468), (565, 490),
                 (638, 513), (718, 532), (768, 578), (762, 642), (692, 682),
                 (510, 695), (360, 675)]


def draw_bread(cv):
    """Deformed sourdough: tall left lobe, peak line sagging to the right,
    near-horizontal base, right end bulging and drooping. Not a rotated oval."""
    # Chaikin corner-cutting keeps the silhouette faithful to the anchors
    # without Catmull-Rom overshoot sharpening the drooping right end.
    loaf = [(float(x), float(y)) for x, y in BREAD_ANCHORS]
    for _ in range(4):
        nxt = []
        for a, b in zip(loaf, loaf[1:] + loaf[:1]):
            nxt.append((a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25))
            nxt.append((a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75))
        loaf = nxt
    # Corner-cutting shrinks extremes; rescale so the loaf fills its
    # intended 306,451 to 780,700 bounding box exactly.
    xs = [p[0] for p in loaf]
    ys = [p[1] for p in loaf]
    loaf = [(306 + (x - min(xs)) * 474 / (max(xs) - min(xs)),
             451 + (y - min(ys)) * 249 / (max(ys) - min(ys))) for x, y in loaf]
    # Contact shading where the loaf rests on the palms.
    cv.ellipse(512, 690, 168, 20, BREAD_EDGE, alpha=0.30)
    cv.polygon(loaf, BREAD_MID, grad=(BREAD_HI, BREAD_MID, BREAD_LOW, 451, 700))
    # Toasted rim along the lower and right silhouette.
    cv.polyline(loaf, 7, BREAD_EDGE, alpha=0.85, closed=True)
    # Warm highlight sweeping the tall left lobe.
    cv.ellipse(425, 520, 92, 46, (255, 214, 140), alpha=0.26)
    cv.ellipse(405, 502, 52, 24, (255, 232, 180), alpha=0.32)
    # Darker toast patch on the drooping right end.
    cv.ellipse(718, 618, 52, 40, BREAD_LOW, alpha=0.28)
    # Visible flour dusting swept along the top crust, left to right,
    # following the gentle sag so it reads as a baker's loaf at a glance.
    for fx, fy, frx, fry, fa in ((405, 488, 74, 17, 0.38),
                                 (525, 502, 86, 16, 0.34),
                                 (645, 528, 72, 15, 0.36),
                                 (725, 552, 44, 12, 0.32)):
        cv.ellipse(fx, fy, frx, fry, FLOUR_BRIGHT, alpha=fa)
    flour_rng = random.Random(417)
    for _ in range(46):  # bright specks concentrated on the upper crust
        fx = flour_rng.uniform(345, 750)
        # Top edge sags from ~468 (left) to ~545 (right); sit just below it.
        top_y = 468 + max(0.0, fx - 485) * 0.28
        fy = top_y + flour_rng.uniform(4, 52)
        d = flour_rng.uniform(3, 11)
        cv.ellipse(fx, fy, d / 2, d / 3, FLOUR_BRIGHT,
                   alpha=flour_rng.uniform(0.55, 0.95))
    # Three scoring cuts as flat almond slashes angled along the sagging
    # peak line: one large on the left lobe, two smaller rightward.
    def slash(cx, cy, length, width, angle_deg):
        ang = math.radians(angle_deg)
        ux, uy = math.cos(ang), math.sin(ang)
        vx, vy = -uy, ux
        pts = []
        for i in range(25):
            t = i / 24
            along = (t - 0.5) * length
            bulge = math.sin(math.pi * t) * width / 2
            pts.append((cx + ux * along + vx * bulge, cy + uy * along + vy * bulge))
        for i in range(24, -1, -1):
            t = i / 24
            along = (t - 0.5) * length
            bulge = math.sin(math.pi * t) * width / 2
            pts.append((cx + ux * along - vx * bulge, cy + uy * along - vy * bulge))
        return pts

    for cx, cy, length, width, ang in ((442, 522, 172, 54, -12),
                                       (592, 545, 134, 40, -7),
                                       (698, 578, 104, 34, 5)):
        cv.polygon(slash(cx, cy + 7, length, width, ang), BREAD_EDGE, alpha=0.60)
        pts = slash(cx, cy, length, width, ang)
        cv.polygon(pts, (255, 233, 176))
        cv.polyline(pts, 4, BREAD_EDGE, alpha=0.55, closed=True)
        cv.polygon(slash(cx - 4, cy - 5, length * 0.70, width * 0.48, ang),
                   CUT_SHADE, alpha=0.90)


def draw_palms(cv):
    """85x61 palms in front of the loaf base, two finger divider lines each."""
    for x0, y0 in ((313, 625), (644, 631)):
        cv.rrect(x0, y0, x0 + 85, y0 + 61, 27, CREAM, outline=OUTLINE, ow=6,
                 grad_to=CREAM_SHADE)
        for fx in (x0 + 29, x0 + 57):
            cv.capsule((fx, y0 + 12), (fx, y0 + 42), 5, OUTLINE, alpha=0.65)


def draw_flour(cv):
    """35-50 flour specks: head corner, cheek, arms, apron, shoe tips,
    loaf surface and two drifts on the table. Never over eyes/mouth/contour."""
    rng = random.Random(20261217)
    clusters = [
        (368, 176, 28, 15, 7),    # upper-left head corner
        (688, 352, 22, 30, 4),    # outer right cheek area
        (292, 600, 26, 44, 5),    # left arm
        (736, 606, 26, 44, 5),    # right arm
        (512, 742, 92, 16, 6),    # lower apron panel
        (392, 812, 40, 12, 3),    # left shoe tip
        (632, 812, 40, 12, 3),    # right shoe tip
        (452, 560, 120, 52, 7),   # loaf surface
        (300, 906, 120, 26, 6),   # table drift, left
        (726, 922, 120, 26, 6),   # table drift, right
    ]
    for cx, cy, sx, sy, count in clusters:
        for _ in range(count):
            x = cx + rng.uniform(-sx, sx)
            y = cy + rng.uniform(-sy, sy)
            d = rng.uniform(2, 16)
            color = FLOUR_BRIGHT if rng.random() < 0.6 else FLOUR
            cv.ellipse(x, y, d / 2, d / 2 * rng.uniform(0.6, 1.0), color,
                       alpha=rng.uniform(0.45, 0.95))


def downsample(cv):
    """Box-filter the supersampled canvas to 1024x1024 RGB rows."""
    rows = []
    sw = cv.w
    for y in range(H):
        row = bytearray(W * 3)
        top = (y * SS) * sw * 3
        bot = (y * SS + 1) * sw * 3
        for x in range(W):
            i = x * SS * 3
            o = x * 3
            for k in range(3):
                row[o + k] = (cv.px[top + i + k] + cv.px[top + i + 3 + k] +
                              cv.px[bot + i + k] + cv.px[bot + i + 3 + k] + 2) // 4
        rows.append(bytes(row))
    return rows


def png_bytes(rows):
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def render():
    cv = Canvas()
    cv.fill_background()
    draw_table(cv)
    draw_legs_and_shoes(cv)
    draw_body(cv)
    draw_head(cv)
    draw_face(cv)
    draw_arms(cv)
    draw_bread(cv)
    draw_palms(cv)
    draw_flour(cv)
    return png_bytes(downsample(cv))


def main():
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    parent = os.path.dirname(out)
    if parent:
        os.makedirs(parent, exist_ok=True)
    data = render()
    with open(out, "wb") as fh:
        fh.write(data)
    os.chmod(out, 0o644)
    print(f"wrote {out} ({len(data)} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
