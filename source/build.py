#!/usr/bin/env python3
"""Draws every card of the profile and writes README.md. Needs fontTools.

    python3 source/build.py
"""
import math
import re
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets"
FONTS = ROOT / "source" / "fonts"
W = 1200

PAPER, PAPER_HI, PAPER_LO = "#E4C97F", "#F2DEA0", "#C9A657"
INK = "#1D1B2E"
RED, RED_LO = "#A8321F", "#74210F"
TEAL, TEAL_HI, TEAL_LO = "#12837D", "#2BA89C", "#0B5754"
STEEL, HUD = "#B9C2C8", "#FCEE0A"


# ---------- type: every word becomes paths, so no font has to load ----------
def load(name, weight=None):
    f = TTFont(FONTS / name)
    if weight:
        f = instantiateVariableFont(f, {"wght": weight})
    return f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm


FACE = {"display": load("display.ttf"), "body": load("body.ttf", 450), "bold": load("body.ttf", 750)}


class Card:
    def __init__(self, h):
        self.h, self.body, self.glyphs, self.defs, self.park = h, [], {}, [], None

    def add(self, *parts):
        self.body.extend(parts)

    def width(self, s, face, size, track=0):
        gs, cmap, upm = FACE[face]
        return sum(gs[cmap[ord(c)]].width * size / upm + track for c in s) - track

    def text(self, x, y, s, face="body", size=34, fill=INK, anchor="start", track=0, maxw=None):
        gs, cmap, upm = FACE[face]
        w = self.width(s, face, size, track)
        if maxw and w > maxw:
            size, track = size * maxw / w, track * maxw / w
            w = maxw
        x -= {"start": 0, "middle": w / 2, "end": w}[anchor]
        k, uses = size / upm, []
        for c in s:
            name = cmap[ord(c)]
            if c != " ":
                key = f"{face}{ord(c)}"
                if key not in self.glyphs:
                    pen = SVGPathPen(gs)
                    gs[name].draw(pen)
                    self.glyphs[key] = pen.getCommands()
                uses.append(f'<use href="#{key}" transform="translate({x:.1f} {y:.1f}) scale({k:.4f} {-k:.4f})"/>')
            x += gs[name].width * k + track
        self.add(f'<g fill="{fill}">{"".join(uses)}</g>')

    def save(self, name, label):
        defs = "".join(f'<path id="{k}" d="{d}"/>' for k, d in self.glyphs.items())
        grain = ('<filter id="grain" x="0" y="0" width="100%" height="100%">'
                 '<feTurbulence type="fractalNoise" baseFrequency=".8" numOctaves="3" seed="7" stitchTiles="stitch"/>'
                 '<feColorMatrix values="0 0 0 0 .35  0 0 0 0 .22  0 0 0 0 .05  0 0 0 .6 -.18"/></filter>')
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {self.h}" width="{W}" height="{self.h}" '
               f'role="img" aria-label="{label}"><title>{label}</title>'
               f'<defs>{grain}{"".join(self.defs)}{defs}</defs>'
               f'<rect width="{W}" height="{self.h}" fill="{PAPER}"/>'
               f'<rect width="{W}" height="{self.h}" filter="url(#grain)"/>'
               f'<rect x="14" y="14" width="{W - 28}" height="{self.h - 28}" fill="none" stroke="{INK}" stroke-width="5"/>'
               f'<rect x="25" y="25" width="{W - 50}" height="{self.h - 50}" fill="none" stroke="{INK}" stroke-width="1.5"/>'
               f'{"".join(self.body)}</svg>\n')
        (OUT / name).write_text(svg)
        if "<animate" in svg:
            if self.park:
                svg = re.sub(r"<g><animateMotion[^>]*/>", f'<g transform="translate({self.park[0]:.1f} {self.park[1]:.1f})">', svg)
            svg = re.sub(r"<animate\w*\b[^>]*/>", "", svg)
            (OUT / name.replace(".svg", "-still.svg")).write_text(svg)


# ---------- isometric solids ----------
class Iso:
    def __init__(self, ox, oy, s):
        self.ox, self.oy, self.s = ox, oy, s

    def p(self, x, y, z=0):
        return (self.ox + (x - y) * .866 * self.s, self.oy + (x + y) * .5 * self.s - z * self.s)

    def poly(self, pts, fill, sw=1.6, stroke=INK):
        d = " ".join(f"{a:.1f},{b:.1f}" for a, b in (self.p(*q) for q in pts))
        return f'<polygon points="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"/>'

    def line(self, a, b, sw=1.4, stroke=INK):
        (x1, y1), (x2, y2) = self.p(*a), self.p(*b)
        return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round"/>'

    def dot(self, q, r, fill=INK):
        x, y = self.p(*q)
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{fill}"/>'

    def box(self, x, y, z, w, d, h, top, left, right):
        """left is the face at y+d, right is the face at x+w."""
        a, b = x + w, y + d
        return (self.poly([(x, b, z), (a, b, z), (a, b, z + h), (x, b, z + h)], left)
                + self.poly([(a, y, z), (a, b, z), (a, b, z + h), (a, y, z + h)], right)
                + self.poly([(x, y, z + h), (a, y, z + h), (a, b, z + h), (x, b, z + h)], top))

    def disc(self, cx, cy, z, r, h, top, side, teeth=0, turn=0):
        def ring(zz):
            n = teeth * 4 if teeth else 40
            out = []
            for i in range(n):
                t = math.tau * i / n + turn
                rr = r if not teeth or i % 4 < 2 else r * .8
                out.append((cx + rr * math.cos(t), cy + rr * math.sin(t), zz))
            return out
        lo, hi = ring(z), ring(z + h)
        n = len(lo)
        # walls, far to near
        order = sorted(range(n), key=lambda i: lo[i][0] + lo[i][1])
        walls = "".join(self.poly([lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i]], side, .9) for i in order)
        return walls + self.poly(hi, top)


GOLD = (PAPER_HI, PAPER_LO, "#9E7D35")
SEA = (TEAL_HI, TEAL, TEAL_LO)
BRICK = ("#C8492F", RED, RED_LO)
DARK = ("#4A4764", "#2E2B44", INK)
METAL = ("#DDE3E6", STEEL, "#7D8A93")


# ---------- motion: redraw a part at many moments, animate whatever changed ----------
def morph(render, n, dur, discrete=False):
    frames = [re.findall(r"<(\w+)([^<>]*)/>", render(i / n)) for i in range(n)]
    out = []
    for j, (tag, raw) in enumerate(frames[0]):
        base = re.findall(r'([\w-]+)="([^"]*)"', raw)
        others = [dict(re.findall(r'([\w-]+)="([^"]*)"', fr[j][1])) for fr in frames]
        moves = ""
        for key, _ in base:
            values = [o[key] for o in others]
            if len(set(values)) == 1:
                continue
            if not discrete:
                values.append(values[0])
            mode = ' calcMode="discrete"' if discrete else ""
            moves += f'<animate attributeName="{key}" values="{";".join(values)}" dur="{dur}s"{mode} repeatCount="indefinite"/>'
        out.append(f"<{tag}{raw}>{moves}</{tag}>" if moves else f"<{tag}{raw}/>")
    return "".join(out)


def ease(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def back(x):
    """ease out with a small overshoot"""
    x = min(1, max(0, x)) - 1
    return 1 + 2.7 * x ** 3 + 1.7 * x ** 2


def track_of(t, keys):
    """keys: (time, value) pairs over one loop; eased between neighbours, wrapping round."""
    keys = [(keys[-1][0] - 1, keys[-1][1])] + keys + [(keys[0][0] + 1, keys[0][1])]
    for (a, va), (b, vb) in zip(keys, keys[1:]):
        if a <= t <= b:
            m = ease((t - a) / (b - a)) if b > a else 1
            return tuple(p + (q - p) * m for p, q in zip(va, vb))
    return keys[0][1]


# ---------- the four stations, each built around a local origin ----------
DRAWERS = {(1, 1): .86, (2, 0): .19, (0, 2): .52}   # when each one starts to open


def pull(t, start):
    d = (t - start) % 1
    if d < .14:
        return back(d / .14)
    if d < .28:
        return 1
    if d < .36:
        return 1 - ((d - .28) / .08) ** 2
    return 0


def cabinet(iso, x, y, k):
    """Data: a card catalogue whose drawers open and slam."""
    front = y + 2 * k

    def cell(row, col):
        u, z = x + (.18 + col * .93) * k, (.68 + row * .86) * k
        return u, z, [(u, front, z), (u + .8 * k, front, z), (u + .8 * k, front, z + .7 * k), (u, front, z + .7 * k)]

    body = []
    for lx, ly in ((0, 0), (2.7, 0), (0, 1.7), (2.7, 1.7)):
        body.append(iso.box(x + lx * k, y + ly * k, 0, .3 * k, .3 * k, .5 * k, *DARK))
    body.append(iso.box(x, y, .5 * k, 3 * k, 2 * k, 2.8 * k, *GOLD))
    body.append(iso.box(x - .12 * k, y - .12 * k, 3.3 * k, 3.24 * k, 2.24 * k, .28 * k, *DARK))
    for row in range(3):
        for col in range(3):
            u, z, face = cell(row, col)
            if (row, col) in DRAWERS:
                body.append(iso.poly(face, INK))
                continue
            body.append(iso.poly(face, PAPER_HI, 1.2))
            body.append(iso.line((u + .22 * k, front, z + .47 * k), (u + .58 * k, front, z + .47 * k), 2.4, RED))
            body.append(iso.dot((u + .4 * k, front, z + .22 * k), 1.6 * k))

    def drawers(t):
        o = []
        for row, col in sorted(DRAWERS):
            u, z, _ = cell(row, col)
            d = .02 + 1.08 * pull(t, DRAWERS[(row, col)])
            o.append(iso.box(u, front, z + .1 * k, .8 * k, d * k, .35 * k, *GOLD))
            for i in range(5):
                at = max(0, d - 1.1 + .12 + i * .18)
                tall = (.24 + .08 * (i % 2)) * min(1, max(0, (d - .95 + i * .18) * 3))
                o.append(iso.box(u + .1 * k, front + at * k, z + .45 * k, .6 * k, .06 * k if tall else 0, tall * k, *SEA))
            face_at = front + d * k
            o.append(iso.box(u, face_at - .02 * k, z, .8 * k, .04 * k, .7 * k, GOLD[0], PAPER_HI, GOLD[2]))
            o.append(iso.line((u + .22 * k, face_at + .02 * k, z + .47 * k), (u + .58 * k, face_at + .02 * k, z + .47 * k), 2.4, RED))
            o.append(iso.dot((u + .4 * k, face_at + .02 * k, z + .22 * k), 1.6 * k))
        return "".join(o)

    inner = "".join(body) + morph(drawers, 60, 6)

    # squash after every slam, and a slow lean
    def squash(t):
        total = 0
        for start in DRAWERS.values():
            since = (t - start - .36) % 1
            total += .06 * math.exp(-since * 16) * math.sin(since * 62)
        return total

    n = 90
    scales = ";".join(f"{1 + .7 * squash(i / n):.4f} {1 - squash(i / n):.4f}" for i in range(n + 1))
    leans = ";".join(f"{1.8 * math.sin(math.tau * i / n):.2f}" for i in range(n + 1))
    bx, by = iso.p(x + 1.5 * k, y + k, 0)
    return (f'<g transform="translate({bx:.1f} {by:.1f})"><g><animateTransform attributeName="transform" type="scale" values="{scales}" dur="6s" repeatCount="indefinite"/>'
            f'<g><animateTransform attributeName="transform" type="rotate" values="{leans}" dur="6s" repeatCount="indefinite"/>'
            f'<g transform="translate({-bx:.1f} {-by:.1f})">{inner}</g></g></g></g>')


def engine(iso, x, y, k):
    """Core: two meshed gears that never stop."""
    o = [iso.box(x, y, 0, 3.4 * k, 2.6 * k, .9 * k, *DARK),
         iso.box(x + .15 * k, y + .15 * k, .9 * k, 3.1 * k, 2.3 * k, .18 * k, *METAL)]
    for cx, cy, r, c, turn in ((1.1, .95, .82, BRICK, 1), (2.3, 1.55, .66, SEA, -1)):
        px, py = x + cx * k, y + cy * k

        def wheel(t, px=px, py=py, r=r, c=c, turn=turn):
            a = turn * t * math.tau / 10   # one tooth per loop, so it closes on itself
            key = (px + .48 * r * k * math.cos(a * 1), py + .48 * r * k * math.sin(a * 1), 1.43 * k)
            return (iso.disc(px, py, 1.08 * k, r * k, .34 * k, c[0], c[1], 10, a)
                    + iso.dot(key, 2.6 * k, PAPER_HI))

        o.append(morph(wheel, 20, 1.1, discrete=True))
        o.append(iso.disc(px, py, 1.42 * k, .2 * k, .34 * k, METAL[0], METAL[2]))
        o.append(iso.dot((px, py, 1.76 * k), 1.8 * k))

    def controls(t):
        out = []
        for i, lean in enumerate((-.35, .3)):
            px = x + (2.55 + i * .42) * k
            tilt = lean * math.cos(math.tau * (t + i * .3))
            tip = (px + tilt * k, y + .55 * k, 2.35 * k)
            out.append(iso.line((px, y + .55 * k, 1.08 * k), tip, 4 * k))
            out.append(iso.dot(tip, 4.2 * k, RED))
        for i in range(5):
            out.append(iso.dot((x + (.45 + i * .6) * k, y + 2.6 * k, .45 * k), 2.6 * k, HUD if i == int(t * 10) % 5 else PAPER))
        return "".join(out)

    o.append(morph(controls, 40, 4))
    return "".join(o)


LAYOUTS = [   # side, hero, card, card as (u, z, width, height) on the screen face
    ((.36, 1.76, .72, 1.55), (1.22, 2.5, 2.02, .81), (1.22, 1.76, .95, .6), (2.29, 1.76, .95, .6)),
    ((.36, 1.76, .36, 1.55), (.86, 1.76, 1.5, 1.55), (2.5, 2.6, .74, .71), (2.5, 1.76, .74, .71)),
    ((.36, 1.76, .72, 1.55), (1.22, 1.76, 2.02, .5), (1.22, 2.84, 2.02, .47), (1.22, 2.32, 2.02, .44)),
]
CLICKS = (.27, .6, .93)


def screen(iso, x, y, k):
    """Interface: an app being used; a click rearranges it."""
    base = [iso.box(x, y, 0, 3.6 * k, 1.4 * k, .3 * k, *DARK)]
    for px in (.45, 2.85):
        base.append(iso.box(x + px * k, y + .55 * k, .3 * k, .3 * k, .3 * k, 1.1 * k, *METAL))
    f = y + .9 * k

    def on(u, z):
        return (x + u * k, f, z * k)

    def pane(u, z, w, h, fill, sw=1.2):
        return iso.poly([on(u, z), on(u + w, z), on(u + w, z + h), on(u, z + h)], fill, sw)

    panel = [iso.box(x, y + .5 * k, 1.4 * k, 3.6 * k, .4 * k, 2.7 * k, *GOLD),
             pane(.22, 1.62, 3.16, 2.26, PAPER_HI), pane(.36, 3.45, 2.88, .3, INK)]
    for i in range(3):
        panel.append(iso.dot(on(.55 + i * .2, 3.6), 1.6 * k, PAPER))
    for px, pz in ((.1, 1.5), (3.5, 1.5), (.1, 4.0), (3.5, 4.0)):
        panel.append(iso.dot(on(px, pz), 1.5 * k))

    def app(t):
        boxes = []
        for part in range(4):
            keys = []
            for i, click in enumerate(CLICKS):
                keys += [((click + .02) % 1, LAYOUTS[i][part]), ((click + .14) % 1, LAYOUTS[(i + 1) % 3][part])]
            boxes.append(track_of(t, sorted(keys)))
        o = [pane(*b, fill) for b, fill in zip(boxes, (TEAL, RED, TEAL_HI, TEAL_HI))]
        su, sz, sw_, sh = boxes[0]
        pick = track_of(t, [(.1, (0,)), (.28, (1,)), (.45, (1,)), (.62, (2,)), (.8, (2,)), (.95, (0,))])[0]
        o.append(pane(su + .05, sz + sh - .38 - pick * .32, sw_ - .1, .2, TEAL_LO, 0))
        for i in range(4):
            o.append(iso.line(on(su + .1, sz + sh - .28 - i * .32), on(su + sw_ - .1, sz + sh - .28 - i * .32), 2, PAPER))
        hu, hz, hw, hh = boxes[1]
        o.append(iso.line(on(hu + .14, hz + hh - .17), on(hu + hw * .62, hz + hh - .17), 3, PAPER_HI))
        o.append(iso.line(on(hu + .14, hz + hh - .33), on(hu + hw * .42, hz + hh - .33), 2, PAPER))
        cu, cz = track_of(t, [(.04, (2.0, 2.2)), (.25, (2.8, 2.05)), (.33, (2.8, 2.05)), (.57, (.7, 2.6)),
                              (.66, (.7, 2.6)), (.9, (2.1, 2.9)), (.97, (2.1, 2.9))])
        since = min((t - c) % 1 for c in CLICKS)
        ring = since / .09 if since < .09 else 0
        o.append(iso.poly([on(cu + .3 * ring * math.cos(math.tau * i / 12), cz + .3 * ring * math.sin(math.tau * i / 12)) for i in range(12)],
                          "none", 3 * (1 - ring) if ring else 0))
        arrow = ((0, 0), (0, -.46), (.11, -.35), (.2, -.52), (.29, -.47), (.2, -.31), (.34, -.3))
        o.append(iso.poly([on(cu + a, cz + b) for a, b in arrow], "#FFFFFF", 1.8))
        return "".join(o)

    floating = ";".join(f"0 {3 - 3 * math.cos(math.tau * i / 24):.2f}" for i in range(25))
    return ("".join(base)
            + f'<g><animateTransform attributeName="transform" type="translate" values="{floating}" dur="4.5s" repeatCount="indefinite"/>'
            + "".join(panel) + morph(app, 90, 9) + "</g>")


def mast(iso, x, y, k):
    """Reach: a signal mast with a flag in the wind."""
    o = [iso.box(x, y, 0, 2 * k, 2 * k, .35 * k, *DARK),
         iso.box(x + .4 * k, y + .4 * k, .35 * k, 1.2 * k, 1.2 * k, .35 * k, *METAL)]
    cx, cy = x + k, y + k
    o.append(iso.box(cx - .13 * k, cy - .13 * k, .7 * k, .26 * k, .26 * k, 5.1 * k, *GOLD))
    for z, half in ((3.3, 1.15), (4.0, .85)):
        o.append(iso.box(cx - half * k, cy - .07 * k, z * k, 2 * half * k, .14 * k, .14 * k, *DARK))
        for s in (-1, 1):
            o.append(iso.disc(cx + s * (half - .12) * k, cy, (z + .14) * k, .11 * k, .25 * k, TEAL_HI, TEAL))
    for sx, sy in ((0, 2), (2, 0), (2, 2)):
        o.append(iso.line((cx, cy, 3.3 * k), (x + sx * k, y + sy * k, .35 * k), 1))
    px, py = iso.p(cx, cy, 6.55 * k)
    u = iso.s * k

    def cloth(t, parts=12):
        gust = 1 + .3 * math.sin(math.tau * t) + .12 * math.sin(math.tau * 2 * t)
        top, bottom, slope = [], [], []
        for i in range(parts + 1):
            q = i / parts
            phase = math.tau * (1.35 * q - 3 * t)
            lift = .42 * u * q ** .9 * gust * math.sin(phase)
            sag = .55 * u * q * q * (1.45 - gust * .7)
            xx = px + 3.8 * u * q * (1 - .05 * abs(math.sin(phase)) * q)
            top.append((xx, py + lift + sag))
            bottom.append((xx, py + lift + sag + 1.6 * u * (1 - .72 * q)))
            slope.append(math.cos(phase))
        pts = lambda ps: " ".join(f"{a:.1f},{b:.1f}" for a, b in ps)
        out = []
        for i in range(parts):
            shade = (slope[i] + slope[i + 1]) / 2
            fill = "#D0533A" if shade > .35 else RED_LO if shade < -.35 else RED
            quad = [top[i], top[i + 1], bottom[i + 1], bottom[i]]
            out.append(f'<polygon points="{pts(quad)}" fill="{fill}" stroke="{fill}" stroke-width=".8"/>')
        out.append(f'<polygon points="{pts(top + bottom[::-1])}" fill="none" stroke="{INK}" stroke-width="1.8" stroke-linejoin="round"/>')
        return "".join(out)

    o.append(morph(cloth, 36, 3))
    for i, (dx, dy, dur) in enumerate(((1, -.6, 1.6), (1.6, 2.2, 2.1), (-3.4, 1.1, 1.9))):
        sx, sy = px + dx * u, py + dy * u
        o.append(f'<path d="M{sx:.1f} {sy:.1f} q{.7 * u:.1f} {-.32 * u:.1f} {1.4 * u:.1f} 0 t{1.4 * u:.1f} 0" fill="none" stroke="{TEAL_LO}" '
                 f'stroke-width="2.4" stroke-linecap="round" pathLength="100" stroke-dasharray="34 166" stroke-dashoffset="-20">'
                 f'<animate attributeName="stroke-dashoffset" from="34" to="-166" dur="{dur}s" repeatCount="indefinite"/></path>')
    o.append(iso.line((cx, cy, 5.7 * k), (cx, cy, 6.65 * k), 3))
    o.append(iso.dot((cx, cy, 6.65 * k), 3 * k, STEEL))
    return "".join(o)


STATIONS = [cabinet, engine, screen, mast]


# ---------- the golden spiral ----------
def spiral(radii=(1, 1, 2, 3, 5, 8, 13, 21)):
    """quarter arcs: (centre x, centre y, radius, start angle)"""
    arcs, px, py, a = [], 0.0, 0.0, 0.0
    for r in radii:
        cx, cy = px - r * math.sin(a), py + r * math.cos(a)
        t0 = a - math.pi / 2
        arcs.append((cx, cy, r, t0))
        a += math.pi / 2
        px, py = cx + r * math.cos(a - math.pi / 2), cy + r * math.sin(a - math.pi / 2)
    return arcs


def arc_points(arc, n=24):
    cx, cy, r, t0 = arc
    return [(cx + r * math.cos(t0 + math.pi / 2 * i / n), cy + r * math.sin(t0 + math.pi / 2 * i / n)) for i in range(n + 1)]


def path_of(pts):
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)


def ball(card, r, path=None, dur=11, at=None):
    """A grooved steel ball. It rolls along `path`, or sits at `at`."""
    card.defs.append('<radialGradient id="steel" cx=".35" cy=".3" r=".8"><stop offset="0" stop-color="#fff"/>'
                     f'<stop offset=".35" stop-color="{STEEL}"/><stop offset="1" stop-color="#3D4852"/></radialGradient>')
    grooves = (f'<g fill="none" stroke="{INK}" stroke-width="{r * .09:.1f}" opacity=".75">'
               f'<path d="M{-r * .9} {-r * .4} Q0 {r * .15} {r * .9} {-r * .4}"/>'
               f'<path d="M{-r * .9} {r * .4} Q0 {-r * .15} {r * .9} {r * .4}"/>'
               f'<path d="M0 {-r} Q{r * .55} 0 0 {r}"/></g>')
    spin = '' if not path else '<animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="1.1s" repeatCount="indefinite"/>'
    inner = (f'<circle r="{r}" fill="url(#steel)" stroke="{INK}" stroke-width="2"/><g>{grooves}{spin}</g>'
             f'<circle cx="{-r * .35}" cy="{-r * .4}" r="{r * .17}" fill="#fff" opacity=".85"/>')
    if path:
        return (f'<g><animateMotion dur="{dur}s" repeatCount="indefinite" path="{path}" keyPoints="0;1;1" '
                f'keyTimes="0;.85;1" calcMode="linear"/>{inner}</g>')
    return f'<g transform="translate({at[0]:.1f} {at[1]:.1f})">{inner}</g>'


# ---------- cards ----------
def cover():
    c = Card(620)
    # golden spiral construction, right side
    arcs = spiral()
    pts = [p for a in arcs for p in arc_points(a)]
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
    k = 15.2
    ox, oy = 1150 - (x1 - x0) * k, 62
    T = lambda x, y: (ox + (x - x0) * k, oy + (y - y0) * k)
    for i, (cx, cy, r, t0) in enumerate(arcs[2:], 2):
        ex = [(cx, cy), (cx + r * math.cos(t0), cy + r * math.sin(t0)), (cx + r * math.cos(t0 + math.pi / 2), cy + r * math.sin(t0 + math.pi / 2))]
        xs, ys = [T(*p)[0] for p in ex], [T(*p)[1] for p in ex]
        fill = TEAL if i == 7 else RED if i == 5 else "none"
        c.add(f'<rect x="{min(xs):.1f}" y="{min(ys):.1f}" width="{r * k:.1f}" height="{r * k:.1f}" fill="{fill}" stroke="{INK}" stroke-width="1.5"/>')
    d = path_of([T(*p) for p in pts])
    c.add(f'<path d="{d}" fill="none" stroke="{INK}" stroke-width="13" stroke-linecap="round"/>',
          f'<path d="{d}" fill="none" stroke="{PAPER_HI}" stroke-width="6" stroke-linecap="round"/>')
    c.park = T(*pts[0])
    c.add(ball(c, 25, path=d, dur=9))
    c.text(64, 196, "RAFAEL", "display", 112, INK, maxw=520)
    c.text(64, 310, "VILLA", "display", 112, RED, maxw=520)
    c.add(f'<rect x="64" y="342" width="500" height="10" fill="{INK}"/><rect x="64" y="358" width="500" height="3" fill="{INK}"/>')
    c.text(64, 416, "Full-stack developer", "bold", 40)
    c.text(64, 464, "Co-founder at BajaSource", "body", 34)
    c.text(64, 556, "Nothing ships in a straight line.", "bold", 36, TEAL_LO, maxw=530)
    c.save("cover.svg", "Rafael Villa, full-stack developer and co-founder at BajaSource. Nothing ships in a straight line.")


def route():
    c = Card(900)
    c.text(64, 112, "The route", "display", 62)
    c.text(1136, 108, "Four stages, one road", "body", 34, anchor="end")
    half, r0, grow, end = 16.6, 4.8, 1.12, 9.5
    iso = Iso(600, 132, 19.3)
    mid = half

    def polar(phi, r):
        return (mid + r * math.cos(phi + 2.2), mid + r * math.sin(phi + 2.2))

    side = 2 * half
    for lx, ly in ((0, side - 1.4), (side - 1.4, 0), (side - 1.4, side - 1.4)):
        c.add(iso.box(lx, ly, -3, 1.4, 1.4, 1.8, *DARK))
    c.add(iso.box(0, 0, -1.2, side, side, 1.2, PAPER_LO, "#8A5A2B", "#66401D"))
    c.add(iso.box(.6, .6, 0, side - 1.2, side - 1.2, .12, PAPER_HI, PAPER_LO, "#9E7D35"))
    for i in range(1, int(side)):
        c.add(iso.line((i, side, -.25), (i, side, -.6 if i % 5 else -.9), 1.4, PAPER_HI))
        c.add(iso.line((side, i, -.25), (side, i, -.6 if i % 5 else -.9), 1.4, PAPER_LO))
    for x, y in ((.3, .3), (side - .3, .3), (.3, side - .3), (side - .3, side - .3)):
        c.add(iso.dot((x, y, .02), 3.6))
    for i in range(3, int(side), 3):
        c.add(iso.line((i, .9, .13), (i, side - .9, .13), .8, PAPER_LO))
        c.add(iso.line((.9, i, .13), (side - .9, i, .13), .8, PAPER_LO))
    track = [iso.p(*polar(end * i / 260, r0 + grow * end * i / 260), .14) for i in range(261)]
    d = path_of(track)
    c.add(f'<path d="{d}" fill="none" stroke="{INK}" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/>',
          f'<path d="{d}" fill="none" stroke="{TEAL}" stroke-width="14" stroke-linecap="round" stroke-linejoin="round"/>',
          f'<path d="{d}" fill="none" stroke="{PAPER_HI}" stroke-width="2.5" stroke-dasharray="4 11"/>')
    spots = [(mid, mid), polar(.55, r0 + grow * .55 + 3.6), polar(3.3, r0 + grow * 3.3 + 3.6), polar(4.75, r0 + grow * 4.75 + 3.8)]
    boxes = [(3, 2.2, 1.35), (3.4, 2.6, 1.3), (3.6, 1.4, 1.3), (2, 2, 1.15)]
    placed = []
    for n, ((x, y), (w, depth, k)) in enumerate(zip(spots, boxes)):
        sx, sy = x - w * k / 2, y - depth * k / 2
        placed.append((x + y, n, sx, sy, k, w, depth))
    for _, n, sx, sy, k, *_ in sorted(placed):
        fn = STATIONS[n]
        c.add(fn(iso, sx, sy, k))
    for _, n, sx, sy, k, w, depth in placed:
        px, py = iso.p(sx + w * k, sy + depth * k, 0)
        px -= (w - depth) * k * .43 * iso.s
        name = ("1  Data", "2  Core", "3  Interface", "4  Reach")[n]
        wide = c.width(name, "bold", 32) + 30
        c.add(f'<rect x="{px - wide / 2:.1f}" y="{py + 6:.1f}" width="{wide:.1f}" height="46" fill="{INK}"/>')
        c.text(px, py + 40, name, "bold", 32, PAPER_HI, anchor="middle")
    c.park = track[-1]
    c.add(ball(c, 17, path=d, dur=13))
    c.save("route.svg",
           "A survey table with a spiral road. A steel ball rolls past four stations: data, core, interface and reach.")


def centred(svg, cx, cy, maxw, maxh):
    """Move a drawing so its bounding box sits at cx, cy, shrinking it if needed."""
    pts = [tuple(map(float, p.split(","))) for m in re.findall(r'points="([^"]+)"', svg) for p in m.split()]
    pts += [(float(x), float(y)) for x, y in re.findall(r' x[12]="([-\d.]+)" y[12]="([-\d.]+)"', svg)]
    pts += [(float(x), float(y)) for x, y in re.findall(r' cx="([-\d.]+)" cy="([-\d.]+)"', svg)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    k = min(1, maxw / (max(xs) - min(xs)), maxh / (max(ys) - min(ys)))
    return (f'<g transform="translate({cx} {cy}) scale({k:.3f}) translate({-(min(xs) + max(xs)) / 2:.1f} '
            f'{-(min(ys) + max(ys)) / 2:.1f})">{svg}</g>')


STAGES = [
    ("Data", ["Schemas and multi-tenant models that", "keep every client's records apart."], "", SEA, cabinet, 1.0),
    ("Core", ["Backends and APIs: the rules, the", "permissions, the parts that cannot lie."], "Rides with NestJS", BRICK, engine, 1.0),
    ("Interface", ["Frontends and design, built around", "the people who actually touch them."], "Rides with Next.js and Astro", DARK, screen, .95),
    ("Reach", ["SEO and e-commerce. Getting found,", "then getting bought."], "Rides with Astro and Payload", SEA, mast, .66),
]


def stage(n):
    name, lines, gear, colour, draw, k = STAGES[n]
    c = Card(320)
    c.add(f'<rect x="25" y="25" width="150" height="270" fill="{colour[1]}" stroke="{INK}" stroke-width="3"/>')
    c.text(100, 192, str(n + 1), "display", 110, PAPER_HI, anchor="middle")
    c.text(100, 254, "stage", "bold", 30, PAPER_HI, anchor="middle")
    c.text(212, 106, name, "display", 62)
    for i, s in enumerate(lines):
        c.text(214, 168 + i * 46, s, "body", 34, maxw=690)
    if gear:
        c.text(214, 272, gear, "bold", 30, TEAL_LO)
    if n == 1:
        # one nod to Night City: a HUD tag clipped to the engine
        c.add(f'<path d="M560 58 H806 L826 78 V112 H560 Z" fill="{HUD}" stroke="{INK}" stroke-width="3"/>')
        c.text(576, 96, "SYS // ONLINE", "bold", 28)
    iso = Iso(0, 0, 44)
    art = draw(iso, 0, 0, k)
    c.add(centred(art, 1030, 160, 270, 244))
    c.save(f"stage-{n + 1}.svg", f"Stage {n + 1}, {name}. {' '.join(lines)} {gear}".strip())


def finish():
    c = Card(360)
    # chequered finish band
    for i in range(20):
        for j in range(2):
            c.add(f'<rect x="{25 + i * 57.5}" y="{25 + j * 22}" width="57.5" height="22" fill="{INK if (i + j) % 2 else PAPER_HI}"/>')
    c.add(f'<rect x="25" y="69" width="1150" height="3" fill="{INK}"/>')
    c.text(64, 172, "Finish line", "display", 66)
    c.text(64, 232, "Most of the work is walled off.", "body", 34)
    c.text(64, 310, "bajasource.com", "bold", 44, RED)
    # a very large, very plain sword, planted in the ground
    c.add(f'<g transform="translate(1010 196) rotate(9)" stroke="{INK}" stroke-width="3" stroke-linejoin="round">'
          f'<path d="M-30 -74 H30 L27 108 L0 134 L-27 108 Z" fill="#59606B"/>'
          f'<path d="M0 -74 H30 L27 108 L0 134 Z" fill="#414752"/>'
          f'<path d="M-16 -70 L-14 92 M13 -66 L15 30" stroke="#8B949E" stroke-width="2" fill="none"/>'
          f'<path d="M-30 6 L-19 12 L-30 22 M30 48 L22 54 L30 60" fill="{PAPER}" />'
          f'<rect x="-46" y="-86" width="92" height="14" fill="#2E2B44"/>'
          f'<rect x="-9" y="-122" width="18" height="36" fill="{RED_LO}"/>'
          f'<path d="M-9 -114 L9 -105 M-9 -102 L9 -93" stroke="{PAPER_LO}" fill="none"/>'
          f'<circle cy="-128" r="9" fill="#2E2B44"/></g>')
    c.add(f'<path d="M905 322 q40 -16 78 -12 l14 -13 10 17 q48 -2 108 12 Z" fill="#8A5A2B" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>')
    c.save("finish.svg", "Finish line. Most of the work is walled off. bajasource.com")


RAW = "./assets"


def film(name, alt, href=None):
    tag = (f'<picture><source media="(prefers-reduced-motion: reduce)" srcset="{RAW}/{name}-still.svg">'
           f'<img src="{RAW}/{name}.svg" width="100%" align="top" alt="{alt}"></picture>')
    return f'<a href="{href}">{tag}</a>' if href else tag


def img(name, alt, href=None):
    tag = f'<img src="{RAW}/{name}.svg" width="100%" align="top" alt="{alt}">'
    return f'<a href="{href}">{tag}</a>' if href else tag


def main():
    OUT.mkdir(exist_ok=True)
    cover()
    route()
    for i in range(4):
        stage(i)
    finish()

    parts = [film("cover", "Rafael Villa, full-stack developer and co-founder at BajaSource. Nothing ships in a straight line."),
             film("route", "A golden spiral road with four stations: data, core, interface and reach.")]
    for i, (name, lines, gear, *_) in enumerate(STAGES):
        alt = f"Stage {i + 1}, {name}. {' '.join(lines)} {gear}".strip()
        parts.append(film(f"stage-{i + 1}", alt))
    parts.append(img("finish", "Finish line. Most of the work is walled off. bajasource.com", "https://bajasource.com"))
    (ROOT / "README.md").write_text("<!-- Written by source/build.py -->\n\n<p>\n" + "".join(parts) + "\n</p>\n")


if __name__ == "__main__":
    main()
