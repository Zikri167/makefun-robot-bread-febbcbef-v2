#!/usr/bin/env python3
"""Tiny robot holding a giant lopsided sourdough. Pure stdlib rasterizer."""
import math, os, struct, sys, zlib

W = H = 1024

def clamp(v): return 0 if v < 0 else 255 if v > 255 else int(v)
def mix(a, b, t): return tuple(clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))

class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)
    def span(self, y, x0, x1, color):
        if y < 0 or y >= H: return
        x0 = max(0, int(x0)); x1 = min(W - 1, int(x1))
        if x1 < x0: return
        i = (y * W + x0) * 3
        self.buf[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)
    def span_alpha(self, y, x0, x1, color, alpha):
        if y < 0 or y >= H: return
        x0 = max(0, int(x0)); x1 = min(W - 1, int(x1))
        if x1 < x0: return
        inv = 1.0 - alpha
        i = (y * W + x0) * 3
        seg = bytearray(self.buf[i:i + (x1 - x0 + 1) * 3])
        for ch in range(3):
            table = bytes(clamp(v * inv + color[ch] * alpha) for v in range(256))
            seg[ch::3] = seg[ch::3].translate(table)
        self.buf[i:i + len(seg)] = seg
    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0), int(y1) + 1): self.span(y, x0, x1, color)
    def ellipse(self, cx, cy, rx, ry, color=None, top=None, bottom=None, alpha=1.0):
        y0 = int(cy - ry); y1 = int(cy + ry)
        for y in range(y0, y1 + 1):
            dy = (y - cy) / ry
            if abs(dy) > 1: continue
            dx = rx * math.sqrt(max(0.0, 1 - dy * dy))
            c = color
            if top is not None:
                c = mix(top, bottom, (y - (cy - ry)) / (2 * ry))
            if alpha >= 1.0: self.span(y, cx - dx, cx + dx, c)
            else: self.span_alpha(y, cx - dx, cx + dx, c, alpha)
    def polygon(self, pts, color, alpha=1.0):
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                if alpha >= 1.0: self.span(y, xs[i], xs[i+1], color)
                else: self.span_alpha(y, xs[i], xs[i+1], color, alpha)

    def smooth_closed(self, pts, seg=10):
        out = []; n = len(pts)
        for i in range(n):
            p0, p1 = pts[i-1], pts[i]
            p2, p3 = pts[(i+1) % n], pts[(i+2) % n]
            for j in range(seg):
                t = j / seg; t2 = t*t; t3 = t2*t
                x = 0.5*((2*p1[0]) + (-p0[0]+p2[0])*t + (2*p0[0]-5*p1[0]+4*p2[0]-p3[0])*t2 + (-p0[0]+3*p1[0]-3*p2[0]+p3[0])*t3)
                y = 0.5*((2*p1[1]) + (-p0[1]+p2[1])*t + (2*p0[1]-5*p1[1]+4*p2[1]-p3[1])*t2 + (-p0[1]+3*p1[1]-3*p2[1]+p3[1])*t3)
                out.append((x, y))
        return out
    def polygon_gradient(self, pts, top, bottom):
        ys = [p[1] for p in pts]; y0, y1 = min(ys), max(ys)
        for y in range(int(y0), int(y1) + 1):
            xs = []; n = len(pts)
            for i in range(n):
                x1, yy1 = pts[i]; x2, yy2 = pts[(i+1) % n]
                if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                    xs.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            col = mix(top, bottom, (y - y0) / max(1.0, y1 - y0))
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i+1], col)
    def thick_line(self, x0, y0, x1, y1, r, color, alpha=1.0):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) / max(1.0, r * 0.4)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, r, color, alpha=alpha)
    def curve(self, p0, p1, p2, r0, r1, color, alpha=1.0):
        steps = 60
        for i in range(steps + 1):
            t = i / steps
            x = (1-t)**2 * p0[0] + 2*(1-t)*t*p1[0] + t*t*p2[0]
            y = (1-t)**2 * p0[1] + 2*(1-t)*t*p1[1] + t*t*p2[1]
            r = r0 + (r1 - r0) * t
            self.ellipse(x, y, r, r, color, alpha=alpha)
    def save_png(self, path):
        raw = bytearray()
        stride = W * 3
        for y in range(H):
            raw.append(0)
            raw += self.buf[y*stride:(y+1)*stride]
        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
        png = b"\x89PNG\r\n\x1a\n"
        png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
        png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        png += chunk(b"IEND", b"")
        with open(path, "wb") as f: f.write(png)

class RNG:
    def __init__(self, seed): self.s = seed
    def next(self):
        self.s = (self.s * 1103515245 + 12345) & 0x7fffffff
        return self.s / 0x7fffffff

def draw():
    c = Canvas()
    # --- background: warm gradient + glow + floor ---
    top_bg, bot_bg = (255, 243, 214), (247, 201, 155)
    for y in range(H):
        c.span(y, 0, W - 1, mix(top_bg, bot_bg, y / H))
    for r, a in [(470, 0.035), (400, 0.04), (330, 0.05), (265, 0.055)]:
        c.ellipse(470, 400, r, r * 0.92, (255, 252, 235), alpha=a)
    c.rect(0, 862, W - 1, H - 1, (238, 178, 128))
    c.rect(0, 862, W - 1, 870, (214, 148, 98))
    # contact shadows
    for rx, ry, a in [(380, 46, 0.06), (300, 36, 0.07), (220, 27, 0.08)]:
        c.ellipse(500, 948, rx, ry, (140, 80, 45), alpha=a)

    # --- flour sack prop (left, small, bulging with folded rim) ---
    c.polygon([(92, 954), (104, 868), (122, 848), (188, 848), (204, 868), (216, 954)], (224, 200, 160))
    c.ellipse(154, 922, 58, 36, (232, 210, 174), alpha=0.55)
    c.polygon([(108, 862), (200, 862), (196, 892), (112, 892)], (200, 170, 126))
    c.ellipse(154, 852, 50, 18, (255, 252, 244))
    c.ellipse(136, 842, 28, 14, (255, 255, 250))
    c.ellipse(178, 846, 20, 11, (255, 253, 248))
    c.ellipse(240, 952, 52, 12, (255, 250, 238), alpha=0.7)
    c.ellipse(112, 960, 62, 11, (255, 250, 238), alpha=0.65)

    # --- THE LOAF: ONE clean silhouette, big dome flowing into a drooping tapered tail ---
    loaf_pts = [(100, 362), (128, 258), (232, 170), (382, 118), (548, 122),
                (682, 176), (780, 274), (840, 404), (854, 540), (842, 672),
                (798, 772), (750, 814), (716, 776), (704, 660), (668, 540),
                (566, 492), (436, 480), (306, 474), (202, 456), (140, 432)]
    smooth = c.smooth_closed(loaf_pts)
    ccx, ccy = 475, 405
    outline = [(ccx + (x-ccx)*1.011, ccy + (y-ccy)*1.015) for x, y in smooth]
    c.polygon(outline, (122, 60, 22))
    c.polygon_gradient(smooth, (247, 184, 100), (134, 66, 24))
    # warm crown light, pulled up-left so the top glows and the belly stays deep
    for i in range(20):
        t = i / 19; s = 0.95 - 0.34 * t
        inner = [(ccx - 86*t + (x-ccx)*s, ccy - 74*t + (y-ccy)*s) for x, y in smooth]
        c.polygon(inner, mix((247, 184, 100), (255, 216, 142), t), alpha=0.06)
    # toasted underside: soft dark strokes just inside the bottom edge
    c.curve((180, 418), (420, 446), (640, 490), 15, 18, (118, 56, 19), alpha=0.015)
    c.curve((210, 432), (430, 458), (624, 500), 8, 10, (104, 47, 16), alpha=0.015)
    c.curve((706, 530), (720, 644), (730, 748), 14, 8, (104, 47, 16), alpha=0.015)
    # re-light the crown after the belly shade so only the lower crust darkens
    for i in range(12):
        t = i / 11; s = 0.88 - 0.30 * t
        inner = [(ccx - 70*t + (x-ccx)*s, ccy - 96 - 30*t + (y-ccy)*s*0.72) for x, y in smooth]
        c.polygon(inner, mix((250, 196, 116), (255, 224, 156), t), alpha=0.05)
    # shade inside the absurd drooping tip, plus a lit ridge along its outer edge
    c.curve((736, 560), (748, 682), (752, 786), 26, 11, (110, 52, 18), alpha=0.018)
    c.curve((754, 566), (762, 684), (758, 780), 14, 6, (98, 44, 15), alpha=0.014)
    c.curve((820, 570), (812, 684), (782, 784), 7, 4, (255, 206, 128), alpha=0.035)

    # scoring: exactly two neat bright slashes following the diagonal
    def slash(p0, p1, p2, r):
        # layered cut: cast shadow below, toasted rim, pale crumb, bright core,
        # and a crisp lit lip along the upper edge so the slash reads carved
        layers = [(9, 1.18, (110, 52, 18), 0.30), (4, 1.10, (196, 116, 52), 0.85),
                  (0, 1.0, (250, 226, 172), 1.0), (-5, 0.58, (255, 243, 212), 1.0)]
        for dy, k, col, a in layers:
            for i in range(71):
                t = i / 70
                x = (1-t)**2*p0[0] + 2*(1-t)*t*p1[0] + t*t*p2[0]
                y = (1-t)**2*p0[1] + 2*(1-t)*t*p1[1] + t*t*p2[1] + dy
                rr = r * k * (0.22 + 0.78 * math.sin(math.pi * t) ** 0.7)
                c.ellipse(x, y, rr * 1.55, rr, col, alpha=a)
        for i in range(71):
            t = i / 70
            x = (1-t)**2*p0[0] + 2*(1-t)*t*p1[0] + t*t*p2[0]
            y = (1-t)**2*p0[1] + 2*(1-t)*t*p1[1] + t*t*p2[1] - r * 0.92
            rr = 3.2 * (0.3 + 0.7 * math.sin(math.pi * t) ** 0.8)
            c.ellipse(x, y, rr * 2.2, rr, (255, 222, 160), alpha=0.75)
    slash((252, 372), (432, 284), (604, 216), 26)
    slash((336, 440), (472, 374), (578, 320), 16)
    # crust character: baked speckles (dark + light) kept inside the dome
    rng = RNG(20261218)
    for _ in range(150):
        x = 130 + rng.next() * 660; y = 125 + rng.next() * 360
        if ((x-430)/335)**2 + ((y-300)/205)**2 < 0.90:
            r = 1.2 + rng.next() * 3.2
            col = (146, 78, 30) if rng.next() < 0.45 else (255, 232, 190)
            c.ellipse(x, y, r, r * 0.65, col, alpha=0.13 + rng.next() * 0.12)
    # flour dusting: a few irregular clustered patches, strongest on the crown
    for px, py, ps in [(300, 168, 1.0), (470, 146, 0.85), (612, 196, 0.7),
                       (196, 248, 0.65), (700, 300, 0.5)]:
        for _ in range(9):
            x = px + (rng.next() - 0.5) * 110 * ps
            y = py + (rng.next() - 0.5) * 34 * ps
            c.ellipse(x, y, (12 + rng.next() * 22) * ps, (4 + rng.next() * 7) * ps,
                      (255, 248, 232), alpha=0.10)
        c.ellipse(px, py, 34 * ps, 9 * ps, (255, 250, 238), alpha=0.12)

    # steam curls + tiny heart
    for sx, sy, ph in [(322, 126, 0.0), (552, 122, 2.1)]:
        for i in range(26):
            t = i / 25
            x = sx + math.sin(ph + t * 5.2) * 20 * t
            y = sy - t * 88
            c.ellipse(x, y, 10 - 4*t, 10 - 4*t, (255, 255, 255), alpha=0.55 - 0.3*t)
    hx, hy, hs = 890, 168, 26
    c.ellipse(hx - hs*0.55, hy - hs*0.3, hs*0.62, hs*0.62, (240, 110, 120))
    c.ellipse(hx + hs*0.55, hy - hs*0.3, hs*0.62, hs*0.62, (240, 110, 120))
    c.polygon([(hx - hs*1.05, hy), (hx + hs*1.05, hy), (hx, hy + hs*1.25)], (240, 110, 120))

    # --- ROBOT: bigger hero (~40% up), still tiny vs the loaf, Atlas pose ---
    rx = 425  # robot center x, hero of the frame
    teal_top, teal_bot = (94, 196, 190), (42, 138, 146)
    teal_dark = (28, 100, 108)
    # contact shadows pressed into the loaf underside where the mitts land
    for mx, my in [(215, 462), (625, 502)]:
        c.ellipse(mx, my, 68, 20, (112, 56, 22), alpha=0.08)
        c.ellipse(mx, my, 48, 14, (100, 48, 18), alpha=0.10)
    # flour burst where the tiptoe lands: a ring of puffs + flying specks
    for fx, fy, fr in [(rx-168, 978, 40), (rx-96, 990, 50), (rx-18, 988, 44),
                       (rx+52, 980, 34)]:
        c.ellipse(fx, fy, fr, fr*0.32, (255, 252, 244), alpha=0.55)
        c.ellipse(fx + 12, fy - 12, fr*0.55, fr*0.3, (255, 255, 250), alpha=0.5)
    for bx, by, br in [(rx-168, 952, 12), (rx-128, 938, 9), (rx-52, 950, 10)]:
        c.ellipse(bx, by, br, br*0.66, (255, 255, 250), alpha=0.55)
    # body leaning into the load: top sheared left, hips pushed right
    for y in range(832, 930):
        t = (y - 832) / 98
        half = 102 + 30 * t
        cxb = rx - 20 + 34 * t
        c.span(y, cxb - half, cxb + half, mix(teal_top, teal_bot, t))
    # apron sheared with the lean, still clearly readable and flour dusted
    c.polygon([(rx-106, 848), (rx+56, 840), (rx+100, 922), (rx-68, 928)],
              (255, 246, 226))
    c.polygon([(rx-112, 848), (rx+58, 840), (rx+64, 864), (rx-104, 872)],
              (244, 226, 192))
    c.polygon([(rx-56, 894), (rx+26, 890), (rx+40, 924), (rx-42, 928)],
              (248, 234, 208))
    c.curve((rx-56, 896), (rx-14, 906), (rx+26, 892), 3, 3, (222, 204, 172), alpha=0.9)
    c.ellipse(rx + 16, 886, 26, 16, (255, 255, 255), alpha=0.85)
    c.ellipse(rx - 48, 884, 18, 12, (255, 255, 255), alpha=0.8)
    c.ellipse(rx - 14, 918, 14, 9, (255, 255, 255), alpha=0.75)
    # legs drawn over the apron hem so the pose reads at a glance:
    # left leg stretched to a pointed tiptoe, right leg kicked up and bent
    c.thick_line(rx + 92, 900, rx + 186, 868, 16, teal_dark)   # thigh kicked out
    c.thick_line(rx + 186, 868, rx + 172, 928, 14, teal_dark)  # shin folds down
    c.ellipse(rx + 184, 940, 40, 16, (216, 84, 72))           # airborne shoe
    c.ellipse(rx + 168, 932, 21, 8, (240, 130, 112), alpha=0.8)
    c.thick_line(rx - 72, 912, rx - 92, 960, 16, teal_dark)    # tiptoe leg, near vertical
    c.ellipse(rx - 92, 970, 38, 16, (216, 84, 72))            # tiptoe shoe
    c.polygon([(rx-118, 978), (rx-66, 978), (rx-92, 998)], (216, 84, 72))
    c.ellipse(rx - 106, 962, 20, 7, (240, 130, 112), alpha=0.8)
    # arms: thick, elbows out, driving straight up into both mitts
    c.thick_line(rx - 104, 856, rx - 192, 762, 22, teal_dark)
    c.thick_line(rx - 192, 762, rx - 210, 612, 20, teal_dark)
    c.thick_line(rx + 62, 850, rx + 190, 768, 22, teal_dark)
    c.thick_line(rx + 190, 768, rx + 200, 652, 20, teal_dark)

    def oven_mitt(mx, my, thumb_side):
        # thumb first: an elongated angled lobe, unmistakably a mitt not a glove
        c.thick_line(mx + thumb_side*28, my - 6, mx + thumb_side*68, my + 34, 23,
                     (206, 76, 62))
        c.ellipse(mx + thumb_side*72, my + 40, 25, 31, top=(222, 90, 72), bottom=(182, 58, 48))
        c.curve((mx + thumb_side*40, my - 2), (mx + thumb_side*48, my + 26),
                (mx + thumb_side*44, my + 54), 3, 3, (158, 44, 38), alpha=0.5)
        # paddle body, smaller than before
        c.ellipse(mx, my, 50, 74, top=(232, 98, 80), bottom=(186, 56, 46))
        c.ellipse(mx - 18, my - 30, 24, 30, (248, 140, 118), alpha=0.5)
        # single stitched seam curving down the paddle
        c.curve((mx - 36, my - 46), (mx - 46, my), (mx - 34, my + 46), 3, 3,
                (166, 48, 42), alpha=0.35)
        # crust lip wrapping over the mitt top: pressed into the loaf
        c.ellipse(mx, my - 64, 50, 19, (196, 118, 54), alpha=0.38)
        c.ellipse(mx, my - 72, 38, 13, (214, 140, 70), alpha=0.35)
        # cream cuff, narrower than the paddle
        c.polygon([(mx-46, my+52), (mx+46, my+52), (mx+38, my+98), (mx-38, my+98)],
                  (252, 242, 222))
        c.polygon([(mx+16, my+52), (mx+46, my+52), (mx+38, my+98), (mx+12, my+98)],
                  (238, 224, 196))
        c.curve((mx-40, my+82), (mx, my+89), (mx+40, my+82), 3, 3,
                (214, 196, 164), alpha=0.85)
    # both mitts pressed UP into the loaf underside (tops buried in the crust)
    oven_mitt(215, 505, -1)
    oven_mitt(625, 543, +1)

    # head: big round hero face, gradient + highlight
    c.ellipse(rx, 745, 146, 128, top=(130, 218, 210), bottom=(56, 154, 160))
    for i in range(16):
        t = i / 15
        c.ellipse(rx - 46*t, 745 - 40*t, 146 - 62*t, 128 - 56*t,
                  mix((130, 218, 210), (190, 242, 234), t), alpha=0.16)
    # ear caps + antenna peeking right of the hat
    c.ellipse(rx - 148, 754, 24, 37, teal_dark)
    c.ellipse(rx + 148, 754, 24, 37, teal_dark)
    c.ellipse(rx - 148, 754, 11, 20, (250, 190, 80))
    c.ellipse(rx + 148, 754, 11, 20, (250, 190, 80))
    c.thick_line(rx + 88, 656, rx + 110, 628, 7, teal_dark)
    c.ellipse(rx + 113, 622, 13, 13, (250, 190, 80))
    c.ellipse(rx + 109, 618, 5, 5, (255, 230, 170))
    # chef hat sliding off to the left, one puff drooping past the ear
    c.polygon([(rx-158, 676), (rx-2, 602), (rx+14, 644), (rx-138, 714)], (255, 252, 246))
    c.polygon([(rx-158, 676), (rx-2, 602), (rx+4, 622), (rx-146, 694)], (244, 236, 220))
    c.polygon([(rx-150, 690), (rx+8, 620), (rx+12, 638), (rx-142, 706)], (232, 220, 198))
    c.ellipse(rx - 138, 622, 58, 52, (255, 252, 246))   # drooping side puff
    c.ellipse(rx - 72, 584, 74, 58, (255, 252, 246))
    c.ellipse(rx - 6, 566, 66, 54, (255, 254, 250))
    c.ellipse(rx + 38, 598, 42, 36, (250, 244, 232))
    c.ellipse(rx - 34, 540, 36, 22, (255, 255, 255), alpha=0.95)
    c.ellipse(rx - 116, 640, 28, 15, (255, 255, 255), alpha=0.9)  # flour on hat
    # face: PROUD and delighted, eyes sparkling at the viewer
    for ex in (rx - 57, rx + 57):
        c.ellipse(ex, 748, 39, 47, (255, 255, 255))
        c.ellipse(ex, 757, 22, 28, (34, 42, 58))
        c.ellipse(ex - 8, 745, 9, 11, (255, 255, 255))
        c.ellipse(ex + 9, 768, 5, 6, (255, 255, 255), alpha=0.95)
    # high proud brows, both arched up in triumph
    c.curve((rx-96, 694), (rx-57, 672), (rx-18, 692), 8, 8, teal_dark)
    c.curve((rx+18, 692), (rx+57, 672), (rx+96, 694), 8, 8, teal_dark)
    # wide open grin: dark mouth, small top teeth, big tongue (not clenched)
    pts = []
    for i in range(21):
        t = i / 20
        pts.append((rx - 64 + 128 * t, 798 + 12 * math.sin(math.pi * t)))
    for i in range(20, -1, -1):
        t = i / 20
        pts.append((rx - 64 + 128 * t, 798 + 54 * math.sin(math.pi * t) ** 0.8))
    c.polygon(pts, (124, 50, 46))
    c.ellipse(rx, 838, 38, 16, (236, 124, 122))
    c.ellipse(rx - 12, 831, 16, 7, (248, 160, 152), alpha=0.8)
    # grin cheek creases
    # blush + generous flour on cheeks and head
    c.ellipse(rx - 104, 800, 31, 18, (248, 146, 136), alpha=0.7)
    c.ellipse(rx + 104, 800, 31, 18, (248, 146, 136), alpha=0.7)
    c.ellipse(rx + 108, 702, 24, 14, (255, 255, 255), alpha=0.9)
    c.ellipse(rx + 90, 690, 15, 9, (255, 255, 255), alpha=0.85)
    c.ellipse(rx - 112, 736, 20, 13, (255, 255, 255), alpha=0.85)
    c.ellipse(rx - 88, 820, 16, 10, (255, 255, 255), alpha=0.8)
    return c

def main():
    out = None
    if len(sys.argv) > 1:
        out = sys.argv[1]
    elif os.path.isdir("/output"):
        out = "/output/entry.png"
    else:
        out = "entry.png"
    draw().save_png(out)
    print(out)

if __name__ == "__main__":
    main()
