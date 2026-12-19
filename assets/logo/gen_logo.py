#!/usr/bin/env python3
"""Single source for the ROM's logo ("carbon bonds" mark).

The mark is the LineageOS motif (centre ring and dot, two side rings joined
by a shallow arch) with two extra bonds on each side ring, so each side ring
reads as a three-bond carbon atom of a graphene lattice. Geometry lives in a
240x240 design space; every output is generated from the shapes below, so the
SVGs, Android vector drawables and raster renders cannot drift apart.

    python3 gen_logo.py            writes the SVG and vector drawable set here

Colours: on light backgrounds the Lineage part is teal and the bonds are ink;
on dark backgrounds the Lineage part is a lighter teal and the bonds are light
grey. Screens that are always black (boot animation, recovery) use the light
grey alone, as LineageOS's do.
"""
import math
import os

TEAL = "#167c80"
INK = "#1a1a1a"
LIGHT = "#e6e6e6"
TEAL_DARK = "#3fb6ba"  # TEAL lightened for contrast on dark backgrounds

CENTRE = (120.0, 120.0)
SIDE_DX, SIDE_DY = 62.0, 6.0
BOND_LEN = 40.0

# ring = (centre, radius of the stroke's midline, stroke width)
RING_C = 27.0, 9.0
RING_S = 9.5, 7.0
RING_E = 6.5, 6.0
DOT_R = 12.0
LINE_W = 7.0
GAP = 3.5  # clear space between a line's end and the ring it meets


def outer(ring):
    return ring[0] + ring[1] / 2


def model():
    """Return (eye, bonds): lists of shapes. Shapes are tuples:
    ('ring', (x, y), r, w) | ('dot', (x, y), r) | ('line', p, q, w) | ('quad', p0, p1, p2, w)."""
    cx, cy = CENTRE
    L, R = (cx - SIDE_DX, cy + SIDE_DY), (cx + SIDE_DX, cy + SIDE_DY)
    eye = [("ring", CENTRE, *RING_C), ("dot", CENTRE, DOT_R),
           ("ring", L, *RING_S), ("ring", R, *RING_S)]

    # arch: a quadratic from side ring to side ring over the centre; only the
    # parts outside the centre ring and the side rings are drawn
    p0, p1, p2 = (L[0] + 11, L[1] - 3), (cx, cy - 22), (R[0] - 11, R[1] - 3)
    rs, rc = outer(RING_S) + GAP, outer(RING_C) + GAP
    t_a = _solve(lambda t: _d(_q(p0, p1, p2, t), L) - rs, 0.0, 0.5)
    t_b = _solve(lambda t: _d(_q(p0, p1, p2, t), CENTRE) - rc, 0.0, 0.5)
    eye.append(("quad", *_sub(p0, p1, p2, t_a, t_b), LINE_W))
    eye.append(("quad", *_sub(p0, p1, p2, 1 - t_b, 1 - t_a), LINE_W))

    bonds = []
    for c, angles in ((L, (150, 210)), (R, (30, -30))):
        for a in angles:
            u = (math.cos(math.radians(a)), math.sin(math.radians(a)))
            end = (c[0] + BOND_LEN * u[0], c[1] + BOND_LEN * u[1])
            s = outer(RING_S) + GAP
            e = BOND_LEN - (outer(RING_E) + GAP)
            bonds.append(("line", (c[0] + s * u[0], c[1] + s * u[1]),
                          (c[0] + e * u[0], c[1] + e * u[1]), LINE_W))
            bonds.append(("ring", end, *RING_E))
    return eye, bonds


def _q(p0, p1, p2, t):
    return tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * b + t * t * c for a, b, c in zip(p0, p1, p2))


def _d(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def _solve(f, lo, hi):
    """First root of f on [lo, hi] where f changes sign (bisection)."""
    for _ in range(60):
        mid = (lo + hi) / 2
        if (f(lo) < 0) == (f(mid) < 0):
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _sub(p0, p1, p2, t0, t1):
    """Control points of the quadratic restricted to [t0, t1]."""
    a, c = _q(p0, p1, p2, t0), _q(p0, p1, p2, t1)
    # derivative at t0 scaled to the sub-interval gives the new control point
    d0 = tuple(2 * ((1 - t0) * (b - x) + t0 * (z - b)) for x, b, z in zip(p0, p1, p2))
    b = tuple(a[i] + d0[i] * (t1 - t0) / 2 for i in range(2))
    return a, b, c


def bbox(pad=0.0):
    eye, bonds = model()
    xs, ys = [], []
    for s in eye + bonds:
        if s[0] == "ring":
            r = outer((s[2], s[3]))
            xs += [s[1][0] - r, s[1][0] + r]; ys += [s[1][1] - r, s[1][1] + r]
        elif s[0] == "dot":
            xs += [s[1][0] - s[2], s[1][0] + s[2]]; ys += [s[1][1] - s[2], s[1][1] + s[2]]
        else:
            w = s[-1] / 2
            for p in s[1:-1]:
                xs += [p[0] - w, p[0] + w]; ys += [p[1] - w, p[1] + w]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def n(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


# ---- outputs -------------------------------------------------------------

def svg_shape(s, col):
    if s[0] == "ring":
        return f'<circle cx="{n(s[1][0])}" cy="{n(s[1][1])}" r="{n(s[2])}" fill="none" stroke="{col}" stroke-width="{n(s[3])}"/>'
    if s[0] == "dot":
        return f'<circle cx="{n(s[1][0])}" cy="{n(s[1][1])}" r="{n(s[2])}" fill="{col}"/>'
    if s[0] == "line":
        p, q = s[1], s[2]
        return f'<path d="M{n(p[0])} {n(p[1])}L{n(q[0])} {n(q[1])}" fill="none" stroke="{col}" stroke-width="{n(s[3])}" stroke-linecap="round"/>'
    p0, p1, p2 = s[1:4]
    return f'<path d="M{n(p0[0])} {n(p0[1])}Q{n(p1[0])} {n(p1[1])} {n(p2[0])} {n(p2[1])}" fill="none" stroke="{col}" stroke-width="{n(s[4])}" stroke-linecap="round"/>'


def svg(eye_col, bond_col, view, size=None, title="logo"):
    eye, bonds = model()
    x0, y0, x1, y1 = view
    w, h = x1 - x0, y1 - y0
    dims = f' width="{n(size[0])}" height="{n(size[1])}"' if size else ""
    body = "".join(svg_shape(s, eye_col) for s in eye) + "".join(svg_shape(s, bond_col) for s in bonds)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{n(x0)} {n(y0)} {n(w)} {n(h)}"{dims}>'
            f'<title>{title}</title>{body}</svg>\n')


def svg_auto(view, title="logo"):
    """One SVG for both schemes: follows prefers-color-scheme (README, web)."""
    eye, bonds = model()
    x0, y0, x1, y1 = view
    body = ('<g class="e">' + "".join(svg_shape(s, "currentColor") for s in eye) + '</g>'
            '<g class="b">' + "".join(svg_shape(s, "currentColor") for s in bonds) + '</g>')
    style = (f'<style>.e{{color:{TEAL}}}.b{{color:{INK}}}'
             f'@media (prefers-color-scheme:dark){{.e{{color:{TEAL_DARK}}}.b{{color:{LIGHT}}}}}</style>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{n(x0)} {n(y0)} {n(x1 - x0)} {n(y1 - y0)}">'
            f'<title>{title}</title>{style}{body}</svg>\n')


def vd_path(s, col):
    """Android VectorDrawable <path> for one shape (stroked; vector drawables
    support strokeWidth and round caps on every API level we ship)."""
    if s[0] == "ring":
        (x, y), r, w = s[1], s[2], s[3]
        d = f"M{n(x - r)},{n(y)}a{n(r)},{n(r)} 0 1,0 {n(2 * r)},0a{n(r)},{n(r)} 0 1,0 {n(-2 * r)},0"
        return f'    <path android:pathData="{d}" android:strokeColor="{col}" android:strokeWidth="{n(w)}"/>\n'
    if s[0] == "dot":
        (x, y), r = s[1], s[2]
        d = f"M{n(x - r)},{n(y)}a{n(r)},{n(r)} 0 1,0 {n(2 * r)},0a{n(r)},{n(r)} 0 1,0 {n(-2 * r)},0z"
        return f'    <path android:pathData="{d}" android:fillColor="{col}"/>\n'
    if s[0] == "line":
        p, q = s[1], s[2]
        d = f"M{n(p[0])},{n(p[1])}L{n(q[0])},{n(q[1])}"
        w = s[3]
    else:
        p0, p1, p2 = s[1:4]
        d = f"M{n(p0[0])},{n(p0[1])}Q{n(p1[0])},{n(p1[1])} {n(p2[0])},{n(p2[1])}"
        w = s[4]
    return (f'    <path android:pathData="{d}" android:strokeColor="{col}" '
            f'android:strokeWidth="{n(w)}" android:strokeLineCap="round"/>\n')


def vector(eye_col, bond_col, view, width_dp, height_dp, header=""):
    eye, bonds = model()
    x0, y0, x1, y1 = view
    w, h = x1 - x0, y1 - y0
    paths = "".join(vd_path(s, eye_col) for s in eye) + "".join(vd_path(s, bond_col) for s in bonds)
    return ('<?xml version="1.0" encoding="utf-8"?>\n' + header +
            '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            f'    android:width="{n(width_dp)}dp"\n    android:height="{n(height_dp)}dp"\n'
            f'    android:viewportWidth="{n(w)}"\n    android:viewportHeight="{n(h)}">\n'
            f'  <group android:translateX="{n(-x0)}" android:translateY="{n(-y0)}">\n'
            + paths.replace("    <path", "    <path") +
            '  </group>\n</vector>\n')


WIDE = bbox(pad=4)
x0, y0, x1, y1 = bbox()
side = max(x1 - x0, y1 - y0) * 1.18
SQUARE = (CENTRE[0] - side / 2, CENTRE[1] - side / 2, CENTRE[0] + side / 2, CENTRE[1] + side / 2)

if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    out = {
        "logo-light.svg": svg(TEAL, INK, WIDE),
        "logo-dark.svg": svg(TEAL_DARK, LIGHT, WIDE),
        "logo-mono.svg": svg(INK, INK, WIDE),
        "logo.svg": svg_auto(WIDE),
        "icon-light.svg": svg(TEAL, INK, SQUARE),
        "icon-dark.svg": svg(TEAL_DARK, LIGHT, SQUARE),
    }
    for name, text in out.items():
        with open(os.path.join(here, name), "w") as fh:
            fh.write(text)
    print("wide viewBox", [n(v) for v in WIDE], "square", [n(v) for v in SQUARE])
