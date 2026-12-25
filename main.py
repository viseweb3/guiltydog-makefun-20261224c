#!/usr/bin/env python3
"""Caught Red-Pawed: The Guilty Dog Christmas Picture Contest.

A golden dog sits bolt upright in front of the ruined Christmas dinner,
Santa hat slipping, cranberry sauce on its nose, a turkey bone still in
its mouth, one paw raised in protest -- beside a crooked hand-painted
"NOT ME!" sign signed with a gravy pawprint. A trail of gravy pawprints
leads from the wrecked table straight to the dog, and the cat, perched
on a chair at the edge of the scene, points straight at the culprit.
Rendered procedurally with a pure-stdlib raster canvas (the grader
image has no Pillow) at 2x and downscaled to 1024x1024.
"""
import math
import os
import random
import struct
import zlib

S = 2
W = H = 1024
random.seed(20261224)


# --- Tiny pure-stdlib RGBA raster canvas with a Pillow-shaped API ---
# Scanline-filled shapes, source-over alpha, downsample blur for soft
# glows/shadows, nearest-neighbour rotation for crooked signs, PNG out.
def _rgba(col):
    return col if len(col) == 4 else (col[0], col[1], col[2], 255)


class _Img:
    def __init__(self, size, color=(0, 0, 0, 0)):
        self.size = size
        self.w, self.h = size
        self.buf = bytearray(bytes(_rgba(color)) * (self.w * self.h))
        self.bbox = None  # dirty region [x0, y0, x1, y1] inclusive

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= self.h or col is None:
            return
        r, g, b, a = _rgba(col)
        if a == 0:
            return
        x0 = max(0, int(math.ceil(x0)))
        x1 = min(self.w - 1, int(math.floor(x1)))
        if x1 < x0:
            return
        if self.bbox is None:
            self.bbox = [x0, y, x1, y]
        else:
            bb = self.bbox
            if x0 < bb[0]:
                bb[0] = x0
            if x1 > bb[2]:
                bb[2] = x1
            if y < bb[1]:
                bb[1] = y
            if y > bb[3]:
                bb[3] = y
        base = (y * self.w + x0) * 4
        n = x1 - x0 + 1
        if a >= 255:
            self.buf[base:base + n * 4] = bytes((r, g, b, 255)) * n
            return
        ia = 255 - a
        buf = self.buf
        for i in range(base, base + n * 4, 4):
            da = buf[i + 3]
            if da >= 255:
                buf[i] = (r * a + buf[i] * ia) // 255
                buf[i + 1] = (g * a + buf[i + 1] * ia) // 255
                buf[i + 2] = (b * a + buf[i + 2] * ia) // 255
            elif da == 0:
                buf[i], buf[i + 1], buf[i + 2], buf[i + 3] = r, g, b, a
            else:
                oa = a + da * ia // 255
                buf[i] = (r * a + buf[i] * da * ia // 255) // oa
                buf[i + 1] = (g * a + buf[i + 1] * da * ia // 255) // oa
                buf[i + 2] = (b * a + buf[i + 2] * da * ia // 255) // oa
                buf[i + 3] = oa

    def rectangle(self, b, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = [int(round(v)) for v in b]
        if fill:
            for y in range(y0, y1 + 1):
                self._span(y, x0, x1, fill)
        if outline:
            wdt = int(width)
            for y in range(y0, min(y1, y0 + wdt - 1) + 1):
                self._span(y, x0, x1, outline)
            for y in range(max(y0, y1 - wdt + 1), y1 + 1):
                self._span(y, x0, x1, outline)
            for y in range(y0 + wdt, y1 - wdt + 1):
                self._span(y, x0, x0 + wdt - 1, outline)
                self._span(y, x1 - wdt + 1, x1, outline)

    def ellipse(self, b, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = b
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = max(0.5, (x1 - x0) / 2), max(0.5, (y1 - y0) / 2)
        for y in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
            t = 1 - ((y - cy) / ry) ** 2
            if t < 0:
                continue
            dx = rx * math.sqrt(t)
            if fill:
                self._span(y, cx - dx, cx + dx, fill)
            if outline:
                irx, iry = max(0.0, rx - width), max(0.0, ry - width)
                it = 1 - ((y - cy) / iry) ** 2 if iry else -1
                idx = irx * math.sqrt(it) if it >= 0 else -1
                if idx < 0:
                    self._span(y, cx - dx, cx + dx, outline)
                else:
                    self._span(y, cx - dx, cx - idx, outline)
                    self._span(y, cx + idx, cx + dx, outline)

    def rounded_rectangle(self, b, radius=0, fill=None, outline=None,
                          width=1):
        x0, y0, x1, y1 = b
        r = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)

        def half(y, inset):
            yy0, yy1 = y0 + inset, y1 - inset
            rr = max(0.0, r - inset)
            if y < yy0 or y > yy1:
                return None
            dy = max(yy0 + rr - y, y - (yy1 - rr), 0)
            dx = rr - math.sqrt(max(0.0, rr * rr - dy * dy)) if rr else 0
            return x0 + inset + dx, x1 - inset - dx

        for y in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
            seg = half(y, 0)
            if not seg:
                continue
            if fill:
                self._span(y, seg[0], seg[1], fill)
            if outline:
                inner = half(y, width)
                if not inner or y < y0 + width or y > y1 - width:
                    self._span(y, seg[0], seg[1], outline)
                else:
                    self._span(y, seg[0], inner[0], outline)
                    self._span(y, inner[1], seg[1], outline)

    def polygon(self, pts, fill=None, outline=None, width=1):
        if fill:
            ys = [p[1] for p in pts]
            for y in range(int(math.floor(min(ys))),
                           int(math.ceil(max(ys))) + 1):
                nodes = []
                for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
                    if (ay <= y < by) or (by <= y < ay):
                        nodes.append(ax + (y - ay) * (bx - ax) / (by - ay))
                nodes.sort()
                for i in range(0, len(nodes) - 1, 2):
                    self._span(y, nodes[i], nodes[i + 1], fill)
        if outline:
            self.line(list(pts) + [pts[0]], fill=outline, width=width)

    def line(self, pts, fill=None, width=1, joint=None):
        if fill is None:
            return
        r = max(0.6, width / 2)
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            if abs(by - ay) <= 2 * r and abs(bx - ax) > 4 * abs(by - ay):
                # near-horizontal (e.g. gradient rows): one band fill
                cy = (ay + by) / 2
                self.rectangle([min(ax, bx), cy - r, max(ax, bx), cy + r],
                               fill=fill)
                continue
            if abs(bx - ax) <= 2 * r and abs(by - ay) > 4 * abs(bx - ax):
                cx = (ax + bx) / 2
                self.rectangle([cx - r, min(ay, by), cx + r, max(ay, by)],
                               fill=fill)
                continue
            length = math.hypot(bx - ax, by - ay)
            steps = max(1, int(length / max(1.5, r * 1.1)))
            for i in range(steps + 1):
                t = i / steps
                cx, cy = ax + (bx - ax) * t, ay + (by - ay) * t
                self.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill)

    def _ring(self, b, a0, a1, fill, width, pie=False):
        x0, y0, x1, y1 = b
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = max(0.5, (x1 - x0) / 2), max(0.5, (y1 - y0) / 2)
        irx, iry = max(0.0, rx - width), max(0.0, ry - width)
        sweep = (a1 - a0) % 360 or 360
        for y in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
            t = 1 - ((y - cy) / ry) ** 2
            if t < 0:
                continue
            dx = rx * math.sqrt(t)
            it = 1 - ((y - cy) / iry) ** 2 if iry and not pie else -1
            idx = irx * math.sqrt(it) if it >= 0 else -1
            for x in range(int(math.ceil(cx - dx)),
                           int(math.floor(cx + dx)) + 1):
                if idx >= 0 and cx - idx < x < cx + idx:
                    continue
                ang = math.degrees(math.atan2(y - cy, x - cx)) % 360
                if (ang - a0) % 360 <= sweep:
                    self._span(y, x, x, fill)

    def arc(self, b, a0, a1, fill=None, width=1):
        if fill:
            self._ring(b, a0, a1, fill, width)

    def pieslice(self, b, a0, a1, fill=None, outline=None, width=1):
        if fill:
            self._ring(b, a0, a1, fill, 0, pie=True)

    def alpha_composite(self, other):
        if other.bbox is None:
            return
        x0, y0, x1, y1 = other.bbox
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(self.w - 1, x1), min(self.h - 1, y1)
        src, dst = other.buf, self.buf
        for y in range(y0, y1 + 1):
            base = (y * self.w + x0) * 4
            aplane = bytes(src[base + 3:base + (x1 - x0 + 1) * 4:4])
            if not any(aplane):
                continue
            lo = len(aplane) - len(aplane.lstrip(b"\x00"))
            hi = len(aplane.rstrip(b"\x00"))
            for i in range(base + lo * 4, base + hi * 4, 4):
                a = src[i + 3]
                if a == 0:
                    continue
                if a >= 255 or dst[i + 3] == 0:
                    dst[i:i + 4] = src[i:i + 4]
                else:
                    ia = 255 - a
                    dst[i] = (src[i] * a + dst[i] * ia) // 255
                    dst[i + 1] = (src[i + 1] * a + dst[i + 1] * ia) // 255
                    dst[i + 2] = (src[i + 2] * a + dst[i + 2] * ia) // 255
                    dst[i + 3] = a + dst[i + 3] * ia // 255

    def filter(self, radius):
        # Approximate Gaussian blur: box-downsample the dirty region,
        # box-blur the small copy twice, nearest-upscale back.
        out = _Img(self.size)
        if self.bbox is None or radius <= 0:
            out.buf[:] = self.buf
            out.bbox = self.bbox
            return out
        pad = int(radius * 2)
        x0 = max(0, self.bbox[0] - pad)
        y0 = max(0, self.bbox[1] - pad)
        x1 = min(self.w - 1, self.bbox[2] + pad)
        y1 = min(self.h - 1, self.bbox[3] + pad)
        f = 2 if radius < 16 else 6
        sw = (x1 - x0 + f) // f
        sh = (y1 - y0 + f) // f
        small = bytearray(sw * sh * 4)
        buf = self.buf
        for sy in range(sh):
            for sx in range(sw):
                sr = sg = sb = sa = cnt = 0
                for dy in range(f):
                    yy = y0 + sy * f + dy
                    if yy > y1:
                        break
                    i = (yy * self.w + x0 + sx * f) * 4
                    for dx in range(f):
                        if x0 + sx * f + dx > x1:
                            break
                        sr += buf[i]
                        sg += buf[i + 1]
                        sb += buf[i + 2]
                        sa += buf[i + 3]
                        cnt += 1
                        i += 4
                o = (sy * sw + sx) * 4
                if cnt:
                    small[o] = sr // cnt
                    small[o + 1] = sg // cnt
                    small[o + 2] = sb // cnt
                    small[o + 3] = sa // cnt
        r2 = max(1, int(round(radius / f)))
        for _ in range(2):
            tmp = bytearray(len(small))
            for sy in range(sh):  # horizontal sliding-window pass
                acc = [0, 0, 0, 0]
                row = sy * sw * 4
                for k in range(min(sw, r2 + 1)):
                    i = row + k * 4
                    for c in range(4):
                        acc[c] += small[i + c]
                for sx in range(sw):
                    cnt = min(sw, sx + r2 + 1) - max(0, sx - r2)
                    o = row + sx * 4
                    for c in range(4):
                        tmp[o + c] = acc[c] // cnt
                    add = sx + r2 + 1
                    if add < sw:
                        i = row + add * 4
                        for c in range(4):
                            acc[c] += small[i + c]
                    sub = sx - r2
                    if sub >= 0:
                        i = row + sub * 4
                        for c in range(4):
                            acc[c] -= small[i + c]
            small, tmp = tmp, bytearray(len(small))
            for sx in range(sw):  # vertical sliding-window pass
                acc = [0, 0, 0, 0]
                for k in range(min(sh, r2 + 1)):
                    i = (k * sw + sx) * 4
                    for c in range(4):
                        acc[c] += small[i + c]
                for sy in range(sh):
                    cnt = min(sh, sy + r2 + 1) - max(0, sy - r2)
                    o = (sy * sw + sx) * 4
                    for c in range(4):
                        tmp[o + c] = acc[c] // cnt
                    add = sy + r2 + 1
                    if add < sh:
                        i = (add * sw + sx) * 4
                        for c in range(4):
                            acc[c] += small[i + c]
                    sub = sy - r2
                    if sub >= 0:
                        i = (sub * sw + sx) * 4
                        for c in range(4):
                            acc[c] -= small[i + c]
            small = tmp
        for sy in range(sh):  # nearest upscale into out
            row = bytearray()
            for sx in range(sw):
                i = (sy * sw + sx) * 4
                row += bytes(small[i:i + 4]) * f
            row = row[:(x1 - x0 + 1) * 4]
            for dy in range(f):
                yy = y0 + sy * f + dy
                if yy > y1:
                    break
                o = (yy * self.w + x0) * 4
                out.buf[o:o + len(row)] = row
        out.bbox = [x0, y0, x1, y1]
        return out

    def rotate(self, angle, resample=None, center=None):
        out = _Img(self.size)
        if self.bbox is None:
            return out
        cx, cy = center or (self.w / 2, self.h / 2)
        rad = math.radians(angle)  # Pillow: counter-clockwise
        cosr, sinr = math.cos(rad), math.sin(rad)
        bx0, by0, bx1, by1 = self.bbox
        reach = int(math.hypot(max(cx - bx0, bx1 - cx),
                               max(cy - by0, by1 - cy))) + 2
        dx0, dx1 = max(0, int(cx - reach)), min(self.w - 1, int(cx + reach))
        dy0, dy1 = max(0, int(cy - reach)), min(self.h - 1, int(cy + reach))
        src, dst = self.buf, out.buf
        for y in range(dy0, dy1 + 1):
            for x in range(dx0, dx1 + 1):
                ox, oy = x - cx, y - cy
                sx = int(round(cx + ox * cosr - oy * sinr))
                sy = int(round(cy + ox * sinr + oy * cosr))
                if bx0 <= sx <= bx1 and by0 <= sy <= by1:
                    i = (sy * self.w + sx) * 4
                    if src[i + 3]:
                        o = (y * self.w + x) * 4
                        dst[o:o + 4] = src[i:i + 4]
        out.bbox = [dx0, dy0, dx1, dy1]
        return out

    def convert(self, mode):
        return self

    def resize(self, size, resample=None):
        ow, oh = size
        out = _Img(size)
        fx, fy = self.w // ow, self.h // oh
        if fx <= 1 and fy <= 1:
            out.buf[:] = self.buf[:len(out.buf)]
            return out
        buf = self.buf
        for oy in range(oh):
            for ox in range(ow):
                sr = sg = sb = 0
                for dy in range(fy):
                    i = ((oy * fy + dy) * self.w + ox * fx) * 4
                    for dx in range(fx):
                        sr += buf[i]
                        sg += buf[i + 1]
                        sb += buf[i + 2]
                        i += 4
                n = fx * fy
                o = (oy * ow + ox) * 4
                out.buf[o:o + 4] = bytes((sr // n, sg // n, sb // n, 255))
        return out

    def save(self, path, optimize=None):
        rows = []
        for y in range(self.h):
            row = bytearray(b"\x00")
            base = y * self.w * 4
            for x in range(self.w):
                i = base + x * 4
                row += self.buf[i:i + 3]
            rows.append(bytes(row))

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data +
                    struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))

        png = b"\x89PNG\r\n\x1a\n"
        png += chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h,
                                          8, 2, 0, 0, 0))
        png += chunk(b"IDAT", zlib.compress(b"".join(rows), 6))
        png += chunk(b"IEND", b"")
        with open(path, "wb") as fh:
            fh.write(png)


class Image:
    BICUBIC = 3
    LANCZOS = 1

    @staticmethod
    def new(mode, size, color=(0, 0, 0, 0)):
        return _Img(size, color)


class ImageDraw:
    @staticmethod
    def Draw(img):
        return img


class ImageFilter:
    @staticmethod
    def GaussianBlur(radius):
        return radius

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
    "W": "10001 10001 10001 10101 10101 11011 10001",
    "X": "10001 01010 00100 00100 00100 01010 10001",
    "Y": "10001 01010 00100 00100 00100 00100 00100",
    "Z": "11111 00001 00010 00100 01000 10000 11111",
    "!": "00100 00100 00100 00100 00100 00000 00100",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}


def P(v):
    return int(round(v * S))


def box(x0, y0, x1, y1):
    return [P(x0), P(y0), P(x1), P(y1)]


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgrad(img, top, bottom, y0=0, y1=H):
    d = ImageDraw.Draw(img)
    for y in range(y0, y1):
        d.line([(0, P(y)), (P(W), P(y) + S)],
               fill=lerp(top, bottom, (y - y0) / max(1, y1 - y0)), width=S)


def ell(d, cx, cy, rx, ry, fill, outline=None, width=1):
    d.ellipse(box(cx - rx, cy - ry, cx + rx, cy + ry),
              fill=fill, outline=outline, width=P(width))


def poly(d, pts, fill, outline=None, width=1):
    d.polygon([(P(x), P(y)) for x, y in pts], fill=fill,
              outline=outline, width=P(width))


def line(d, pts, fill, width=3, joint="curve"):
    d.line([(P(x), P(y)) for x, y in pts], fill=fill, width=P(width), joint=joint)


def rrect(d, x0, y0, x1, y1, r, fill, outline=None, width=1):
    d.rounded_rectangle(box(x0, y0, x1, y1), radius=P(r), fill=fill,
                        outline=outline, width=P(width))


def blob(d, cx, cy, rx, ry, wobble, seed, fill):
    rnd = random.Random(seed)
    pts = []
    for i in range(56):
        a = i / 56 * math.tau
        r = 1 + wobble * math.sin(a * 3 + seed) + rnd.uniform(-wobble, wobble) * 0.55
        pts.append((cx + math.cos(a) * rx * r, cy + math.sin(a) * ry * r))
    poly(d, pts, fill)


def soft(img, draw_fn, blur):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(P(blur))))


def paw(d, cx, cy, size, angle, fill):
    ca, sa = math.cos(angle), math.sin(angle)

    def rot(dx, dy):
        return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)

    pad = [rot(math.cos(a) * size * 0.62, math.sin(a) * size * 0.5)
           for a in [i / 28 * math.tau for i in range(28)]]
    poly(d, pad, fill)
    for dx, dy, r in [(-0.78, -0.62, 0.30), (-0.27, -0.92, 0.33),
                      (0.27, -0.92, 0.33), (0.78, -0.62, 0.30)]:
        x, y = rot(dx * size, dy * size)
        ell(d, x, y, r * size, r * size * 1.25, fill)


def star(d, cx, cy, r, fill, rot=-math.pi / 2):
    pts = []
    for i in range(10):
        a = rot + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    poly(d, pts, fill)


def heart(d, cx, cy, r, fill):
    pts = []
    for i in range(48):
        t = i / 48 * math.tau
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * r / 16, cy - y * r / 16))
    poly(d, pts, fill)


def text(d, cx, cy, s, px, fill):
    s = s.upper()
    w = len(s) * 6 * px - px
    x = cx - w / 2
    y = cy - 3.5 * px
    for ch in s:
        rows = FONT.get(ch, FONT[" "]).split()
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == "1":
                    d.rectangle(box(x + rx * px, y + ry * px,
                                    x + (rx + 1) * px - px * 0.03,
                                    y + (ry + 1) * px - px * 0.03), fill=fill)
        x += 6 * px
    return w


def lights(d, pts, seed=1):
    rnd = random.Random(seed)
    cols = [(255, 90, 80), (255, 205, 80), (110, 220, 160),
            (110, 180, 255), (255, 140, 210)]
    line(d, pts, (30, 60, 45), 3)
    for i, (x, y) in enumerate(pts):
        c = cols[i % len(cols)]
        ell(d, x, y + 8, 7, 9, c)
        ell(d, x - 2, y + 4, 2.2, 3, (255, 255, 240))
        if rnd.random() < 0.5:
            star(d, x + 12, y + 2, 4, (255, 240, 180))


def main():
    img = Image.new("RGBA", (P(W), P(H)), (0, 0, 0, 255))
    vgrad(img, (46, 92, 76), (24, 54, 46), 0, 770)
    d = ImageDraw.Draw(img)

    # wallpaper diamonds + warm glow behind the dog
    for gx in range(40, 1024, 92):
        for gy in range(50, 740, 92):
            poly(d, [(gx, gy - 9), (gx + 9, gy), (gx, gy + 9), (gx - 9, gy)],
                 (58, 108, 90))
    soft(img, lambda dd: ell(dd, 470, 560, 360, 360, (255, 205, 130, 90)), 60)
    d = ImageDraw.Draw(img)

    # floor boards
    vgrad(img, (122, 82, 52), (84, 54, 34), 770, 1024)
    d = ImageDraw.Draw(img)
    for y in (812, 862, 918, 978):
        line(d, [(0, y), (1024, y)], (70, 44, 28), 3)
    for x in range(60, 1024, 170):
        line(d, [(x, 770), (x - 46, 1024)], (76, 48, 30), 3)
    ell(d, 480, 945, 360, 62, (150, 48, 52))
    ell(d, 480, 945, 322, 50, (176, 62, 62))
    ell(d, 480, 945, 250, 36, (196, 82, 76))

    # garland + lights across the top
    for cx in range(60, 1024, 120):
        pts = [(cx - 60 + i * 12, 34 + 26 * math.sin(i / 10 * math.pi))
               for i in range(11)]
        lights(d, pts, seed=cx)

    # ---- Christmas tree, left ----
    rrect(d, 128, 742, 196, 800, 8, (96, 58, 36))
    for i, (ty, tw) in enumerate([(700, 300), (590, 262), (480, 218),
                                  (378, 168), (288, 116)]):
        blob(d, 162, ty, tw / 2, 96, 0.10, 10 + i, (34, 104, 62) if i % 2 else (42, 122, 72))
        blob(d, 140, ty - 26, tw / 3.2, 56, 0.12, 30 + i, (56, 146, 88))
    star(d, 162, 196, 34, (255, 214, 84))
    star(d, 162, 196, 20, (255, 236, 150))
    rnd = random.Random(7)
    for i in range(46):
        ty = 300 + (i % 10) * 44 + rnd.uniform(-14, 14)
        spread = 34 + (ty - 280) * 0.22
        x = 162 + ((i * 37) % 100 / 100 - 0.5) * 2 * spread
        c = rnd.choice([(232, 76, 76), (255, 205, 84), (120, 200, 255),
                        (255, 150, 205), (240, 240, 230)])
        ell(d, x, ty, 10, 10, c)
        ell(d, x - 3, ty - 3, 3, 3, (255, 255, 255))
    for gx, gc, rc in [(66, (196, 58, 66), (255, 214, 84)),
                       (238, (58, 110, 170), (255, 150, 150)),
                       (150, (70, 150, 110), (255, 230, 150))]:
        rrect(d, gx - 34, 796, gx + 34, 852, 6, gc)
        rrect(d, gx - 38, 786, gx + 38, 802, 5, gc)
        line(d, [(gx, 786), (gx, 852)], rc, 9)
        ell(d, gx - 12, 778, 13, 8, rc)
        ell(d, gx + 12, 778, 13, 8, rc)

    # ---- crooked NOT ME sign ----
    sign = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sign)
    rrect(sd, 648, 128, 972, 252, 16, (250, 240, 214), (150, 96, 52), 7)
    text(sd, 788, 190, "NOT ME", 7, (178, 48, 52))
    paw(sd, 928, 200, 26, 0.3, (122, 76, 40))
    line(sd, [(700, 128), (760, 84)], (90, 60, 38), 4)
    line(sd, [(920, 128), (860, 84)], (90, 60, 38), 4)
    ell(sd, 810, 82, 9, 9, (70, 48, 30))
    img.alpha_composite(sign.rotate(4, resample=Image.BICUBIC, center=(P(810), P(190))))
    d = ImageDraw.Draw(img)

    # ---- wrecked dinner table, right ----
    soft(img, lambda dd: ell(dd, 790, 842, 250, 34, (0, 0, 0, 110)), 16)
    d = ImageDraw.Draw(img)
    for lx in (612, 942):
        rrect(d, lx, 640, lx + 26, 838, 8, (92, 56, 34))
    poly(d, [(560, 596), (992, 572), (1004, 668), (880, 700), (700, 682),
             (548, 652)], (246, 238, 222))
    poly(d, [(560, 596), (992, 572), (996, 612), (566, 634)], (255, 250, 238))
    line(d, [(566, 634), (996, 612)], (216, 196, 170), 4)
    # gravy flood on the cloth, dripping off the edge
    blob(d, 760, 612, 150, 30, 0.22, 41, (128, 78, 42))
    blob(d, 760, 606, 110, 20, 0.2, 42, (152, 96, 52))
    for dx, ln in [(640, 66), (720, 96), (812, 58), (884, 82)]:
        line(d, [(dx, 626), (dx + 4, 626 + ln)], (128, 78, 42), 13)
        ell(d, dx + 4, 632 + ln, 10, 13, (128, 78, 42))
    # turkey carcass on a tilted platter
    ell(d, 782, 574, 138, 34, (214, 222, 228))
    ell(d, 782, 566, 122, 28, (238, 244, 248))
    blob(d, 782, 540, 104, 48, 0.08, 43, (196, 128, 72))
    blob(d, 762, 522, 74, 34, 0.08, 44, (220, 154, 92))
    for bx, by, ang in [(700, 520, -0.7), (862, 518, 0.7)]:
        ex, ey = bx + math.sin(ang) * 58, by - math.cos(ang) * 58
        line(d, [(bx, by), (ex, ey)], (250, 244, 226), 15)
        ell(d, ex - 9, ey - 6, 13, 13, (250, 244, 226))
        ell(d, ex + 10, ey - 8, 13, 13, (250, 244, 226))
    for px, py in [(726, 548), (782, 562), (838, 546)]:
        ell(d, px, py, 26, 13, (238, 196, 152))
        ell(d, px, py, 17, 8, (246, 216, 178))
    blob(d, 812, 520, 34, 20, 0.2, 46, (150, 88, 50))
    # tipped candle, fallen glass, scattered peas + cranberries
    line(d, [(612, 600), (676, 576)], (250, 240, 214), 20)
    ell(d, 684, 574, 12, 7, (255, 176, 66))
    ell(d, 684, 574, 6, 4, (255, 226, 140))
    poly(d, [(918, 560), (962, 548), (968, 584), (926, 592)], (190, 220, 235))
    blob(d, 952, 600, 52, 13, 0.25, 45, (150, 44, 62))
    for _ in range(26):
        x, y = rnd.uniform(580, 990), rnd.uniform(596, 660)
        ell(d, x, y, 6, 6, rnd.choice([(104, 176, 92), (196, 52, 66),
                                        (250, 240, 214)]))
    # chair the cat sits on
    rrect(d, 902, 690, 1006, 716, 8, (110, 68, 40))
    for lx in (912, 978):
        rrect(d, lx, 716, lx + 16, 842, 6, (92, 56, 34))
    rrect(d, 972, 540, 1000, 700, 10, (110, 68, 40))

    # ---- THE DOG ----
    soft(img, lambda dd: ell(dd, 452, 928, 240, 40, (0, 0, 0, 120)), 18)
    d = ImageDraw.Draw(img)
    fur, fur_d, cream = (222, 164, 92), (186, 128, 66), (250, 232, 198)
    # tail thumping guiltily behind
    line(d, [(300, 866), (224, 842), (202, 792)], fur_d, 40)
    ell(d, 202, 788, 22, 25, fur_d)
    # body
    blob(d, 452, 788, 196, 168, 0.03, 51, fur)
    blob(d, 452, 824, 128, 122, 0.03, 52, cream)
    # hind paws splayed
    ell(d, 300, 922, 72, 34, fur)
    ell(d, 604, 922, 72, 34, fur)
    for tx in (262, 300, 338, 566, 604, 642):
        line(d, [(tx, 902), (tx, 928)], fur_d, 5)
    # front leg planted in the gravy (right of viewer)
    line(d, [(548, 742), (572, 884)], fur, 62)
    ell(d, 578, 902, 52, 32, cream)
    blob(d, 578, 916, 56, 20, 0.25, 53, (128, 78, 42))
    # raised paw of protest (left of viewer)
    line(d, [(356, 726), (252, 584)], fur, 60)
    ell(d, 242, 562, 46, 52, cream)
    for tx, ty in [(210, 520), (242, 508), (274, 520)]:
        ell(d, tx, ty, 15, 22, cream)
    paw(d, 242, 568, 30, 0, (232, 150, 150))
    # ears pinned back
    blob(d, 306, 470, 58, 150, 0.06, 54, fur_d)
    blob(d, 598, 470, 58, 150, 0.06, 55, fur_d)
    blob(d, 314, 486, 34, 112, 0.06, 56, (166, 110, 56))
    blob(d, 590, 486, 34, 112, 0.06, 57, (166, 110, 56))
    # head
    blob(d, 452, 472, 178, 166, 0.025, 58, fur)
    blob(d, 452, 404, 150, 104, 0.03, 59, (234, 182, 112))
    # muzzle
    blob(d, 452, 566, 104, 76, 0.03, 60, cream)
    # gravy splatter across muzzle + chin drips
    blob(d, 404, 608, 36, 18, 0.3, 61, (128, 78, 42))
    blob(d, 506, 600, 27, 14, 0.3, 62, (140, 86, 46))
    for dx, ln in [(420, 44), (468, 62), (506, 36)]:
        line(d, [(dx, 622), (dx, 622 + ln)], (128, 78, 42), 11)
        ell(d, dx, 628 + ln, 8, 11, (128, 78, 42))
    # turkey bone sticking out of the mouth
    line(d, [(452, 606), (516, 686)], (250, 244, 226), 26)
    ell(d, 510, 700, 21, 21, (250, 244, 226))
    ell(d, 540, 682, 21, 21, (250, 244, 226))
    ell(d, 452, 606, 30, 16, (120, 70, 54))
    # nose with cranberry sauce on top
    blob(d, 452, 532, 42, 30, 0.05, 63, (74, 48, 44))
    ell(d, 436, 520, 13, 8, (150, 116, 108))
    blob(d, 486, 506, 22, 14, 0.3, 64, (196, 52, 66))
    line(d, [(486, 516), (490, 548)], (196, 52, 66), 8)
    # mouth: tiny guilty wobble either side of the bone
    line(d, [(452, 562), (452, 592)], (120, 80, 60), 6)
    pts = [(452 - i * 4, 592 + 7 * math.sin(i / 3)) for i in range(13)]
    line(d, pts, (120, 80, 60), 6)
    pts = [(452 + i * 4, 592 + 7 * math.sin(i / 3 + 1)) for i in range(13)]
    line(d, pts, (120, 80, 60), 6)
    # huge side-glancing eyes, whites showing
    for ex in (372, 532):
        ell(d, ex, 452, 46, 52, (255, 252, 244))
        ell(d, ex + 17, 462, 25, 29, (92, 58, 36))
        ell(d, ex + 17, 462, 13, 16, (34, 22, 18))
        ell(d, ex + 9, 448, 8, 10, (255, 255, 255))
        ell(d, ex + 26, 476, 4, 5, (255, 255, 255))
    # raised worried brows
    line(d, [(330, 386), (376, 366), (416, 380)], fur_d, 13)
    line(d, [(488, 380), (528, 366), (574, 386)], fur_d, 13)
    # blush of shame
    soft(img, lambda dd: (ell(dd, 330, 540, 40, 24, (240, 130, 120, 110)),
                          ell(dd, 574, 540, 40, 24, (240, 130, 120, 110))), 12)
    d = ImageDraw.Draw(img)
    # slipping Santa hat
    poly(d, [(330, 362), (372, 282), (478, 252), (592, 286), (648, 330),
             (606, 368), (470, 332), (368, 380)], (206, 54, 60))
    poly(d, [(478, 252), (592, 286), (648, 330), (580, 344), (500, 300)],
         (224, 72, 76))
    ell(d, 652, 336, 32, 32, (255, 250, 240))
    line(d, [(332, 372), (452, 338), (566, 366)], (255, 250, 240), 38)
    # tinsel collar + bauble
    for i in range(15):
        a = math.pi * (0.12 + 0.76 * i / 14)
        x, y = 452 + math.cos(a) * 138, 640 + math.sin(a) * 62
        c = [(255, 205, 84), (232, 76, 76), (120, 200, 255)][i % 3]
        star(d, x, y, 15, c)
    ell(d, 452, 714, 20, 20, (232, 76, 76))
    ell(d, 445, 707, 6, 6, (255, 255, 255))

    # gravy pawprint trail: table -> dog's planted paw
    for i, (x, y) in enumerate([(880, 884), (792, 916), (706, 890),
                                (640, 928)]):
        paw(d, x, y, 26, 0.5 if i % 2 else -0.4, (128, 78, 42))
    # peas + a broken bauble in the foreground
    for _ in range(18):
        x, y = rnd.uniform(120, 960), rnd.uniform(880, 990)
        ell(d, x, y, 7, 7, rnd.choice([(104, 176, 92), (196, 52, 66)]))
    poly(d, [(150, 946), (196, 930), (188, 966), (158, 972)], (120, 200, 255))
    poly(d, [(206, 952), (238, 942), (232, 970)], (90, 170, 235))

    # ---- the cat: judge, jury, pointing paw ----
    cat, cat_d = (96, 102, 118), (70, 76, 92)
    blob(d, 946, 640, 52, 58, 0.03, 71, cat)
    line(d, [(986, 668), (1012, 600), (1000, 548)], cat_d, 20)
    ell(d, 946, 560, 50, 46, cat)
    poly(d, [(908, 532), (914, 486), (944, 520)], cat)
    poly(d, [(984, 532), (978, 486), (948, 520)], cat)
    poly(d, [(916, 524), (920, 498), (938, 518)], (240, 170, 180))
    poly(d, [(976, 524), (972, 498), (954, 518)], (240, 170, 180))
    for ex in (928, 964):
        ell(d, ex, 556, 11, 13, (140, 220, 150))
        ell(d, ex, 556, 4, 10, (24, 28, 24))
    line(d, [(912, 532), (940, 542)], cat_d, 6)
    line(d, [(980, 532), (952, 542)], cat_d, 6)
    poly(d, [(940, 574), (952, 574), (946, 582)], (240, 150, 160))
    line(d, [(930, 592), (962, 592)], cat_d, 5)
    # pointing paw, aimed at the dog
    line(d, [(912, 626), (824, 606)], cat, 26)
    ell(d, 816, 604, 17, 15, cat)
    line(d, [(816, 604), (782, 600)], cat, 11)
    ell(d, 920, 692, 24, 13, cat)
    ell(d, 972, 692, 24, 13, cat)

    # vignette
    soft(img, lambda dd: dd.rectangle(box(-80, -80, 1104, 1104),
                                      outline=(10, 20, 16, 150), width=P(120)), 70)
    out = img.convert("RGB").resize((1024, 1024), Image.LANCZOS)
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(output_dir, exist_ok=True)
    out.save(os.path.join(output_dir, "entry.png"), optimize=True)


if __name__ == "__main__":
    main()
