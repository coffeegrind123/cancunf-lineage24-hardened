#!/usr/bin/env python3
"""Render the logo into every OS asset that carried the LineageOS logo.

    python3 render_os.py OUT_DIR SRC_DIR

SRC_DIR holds the original assets this replaces (copied out of the tree):
    recovery/res-<dpi>/images/{logo_image,logo_image_switch}.png
OUT_DIR receives a tree laid out like the source projects:
    vendor_lineage/bootanimation/bootanimation.tar
    bootable_recovery/res-<dpi>/images/{logo_image,logo_image_switch,loop000NN}.png
    LineageParts/res/drawable{,-night}/logo_lineage.xml, drawable-nodpi/platlogo_lineage.xml
    SetupWizard/app/src/main/res/drawable{,-night}/logo.xml, raw{,-night}/lottie_welcome.json
    Updater/app/src/main/res/drawable/lineage_mark_tight.xml (one colour; the app tints it)
    AppSetup/res/{mipmap-anydpi,drawable,values}/: AppSetup's adaptive launcher icon
    AppSetup-preview.png: that icon as a round launcher shows it

Geometry and colours come from gen_logo.py. Raster work is drawn at 4x and
downsampled, so edges match an SVG render.
"""
import io
import json
import math
import os
import sys
import tarfile

from PIL import Image, ImageDraw, ImageFilter

import gen_logo as G

SS = 4  # supersampling factor
HEADER = "<!--\n     SPDX-FileCopyrightText: The LineageOS Project\n     SPDX-License-Identifier: Apache-2.0\n-->\n"


def rgb(h, a=255):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (a,)


# ---- raster primitives (all coordinates in design space, mapped by T) -----

class Canvas:
    def __init__(self, w, h, bg=(0, 0, 0, 0)):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w * SS, h * SS), bg)
        self.d = ImageDraw.Draw(self.im)

    def place(self, cx, cy, width):
        """Map the mark's wide bbox so its centre lands at (cx, cy), `width` px wide."""
        x0, y0, x1, y1 = G.bbox()
        self.k = width / (x1 - x0) * SS
        self.ox = cx * SS - (x0 + x1) / 2 * self.k
        self.oy = cy * SS - (y0 + y1) / 2 * self.k

    def p(self, pt):
        return pt[0] * self.k + self.ox, pt[1] * self.k + self.oy

    def ring(self, c, r, w, col):
        x, y = self.p(c)
        ro, ri = (r + w / 2) * self.k, (r - w / 2) * self.k
        self.d.ellipse((x - ro, y - ro, x + ro, y + ro), outline=col, width=max(1, round(ro - ri)))

    def dot(self, c, r, col):
        x, y = self.p(c)
        r *= self.k
        self.d.ellipse((x - r, y - r, x + r, y + r), fill=col)

    def poly(self, pts, w, col):
        pts = [self.p(q) for q in pts]
        wk = w * self.k
        self.d.line(pts, fill=col, width=max(1, round(wk)), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse((x - wk / 2, y - wk / 2, x + wk / 2, y + wk / 2), fill=col)

    def arc(self, c, r, w, col, start, end):
        x, y = self.p(c)
        ro = (r + w / 2) * self.k
        self.d.arc((x - ro, y - ro, x + ro, y + ro), start, end, fill=col, width=max(1, round(w * self.k)))

    def shape(self, s, col, frac=1.0):
        """Draw one model shape; frac < 1 draws a line/curve only partly (from its start)."""
        if s[0] == "ring":
            self.ring(s[1], s[2], s[3], col)
        elif s[0] == "dot":
            self.dot(s[1], s[2], col)
        elif s[0] == "line":
            p, q = s[1], s[2]
            self.poly([p, (p[0] + (q[0] - p[0]) * frac, p[1] + (q[1] - p[1]) * frac)], s[3], col)
        else:
            p0, p1, p2 = s[1:4]
            pts = [G._q(p0, p1, p2, frac * i / 24) for i in range(25)]
            self.poly(pts, s[4], col)

    def image(self):
        return self.im.resize((self.w, self.h), Image.LANCZOS)


def glow(im, radius, strength):
    """Soft halo under bright pixels (the recovery animation's look)."""
    a = im.split()[3] if im.mode == "RGBA" else im.convert("L")
    halo = Image.new("RGBA", im.size, (255, 255, 255, 0))
    halo.putalpha(a.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: int(v * strength)))
    out = Image.alpha_composite(halo, im)
    return out


def on_black(im):
    bg = Image.new("RGBA", im.size, (0, 0, 0, 255))
    return Image.alpha_composite(bg, im).convert("RGB")


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(4))


# ---- boot animation -------------------------------------------------------
# Same structure as LineageOS's: desc.txt plays part0 once, loops part1 until
# boot completes, then plays part2 once. Frames are 1620x540, white on black;
# gen-bootanimation.sh rescales them to the screen width at build time.

BW, BH = 1620, 540
DIM = rgb("#5a5f60")
BRIGHT = rgb("#ffffff")


def ordered_shapes():
    """Shapes in the order a pulse reaches them, with their distance from the centre."""
    eye, bonds = G.model()
    out = []
    for s in eye + bonds:
        if s[0] in ("ring", "dot"):
            c = s[1]
        elif s[0] == "line":
            c = s[1]
        else:
            c = s[1]
        out.append((G._d(c, G.CENTRE), s))
    return out


def boot_frame(t_draw, pulse, fade):
    """t_draw: 0..1 how much of the mark is drawn (intro); pulse: wave front
    distance in design units (None = no wave); fade: 0..1 overall opacity."""
    cv = Canvas(BW, BH)
    cv.place(BW / 2, BH / 2, BW * 0.62)
    shapes = ordered_shapes()
    maxd = max(d for d, _ in shapes) + 20
    for d, s in shapes:
        appear = ease((t_draw * (maxd + 40) - d) / 40)
        if appear <= 0:
            continue
        col = DIM
        if pulse is not None:
            col = mix(DIM, BRIGHT, max(0.0, 1 - abs(pulse - d) / 45))
        col = col[:3] + (round(255 * appear * fade),)
        cv.shape(s, col, frac=appear if s[0] in ("line", "quad") else 1.0)
    return on_black(glow(cv.image(), 10, 0.35))


def bootanimation(out_tar):
    parts = {"part0": [], "part1": [], "part2": []}
    maxd = max(d for d, _ in ordered_shapes()) + 20
    for i in range(60):  # intro: the mark grows outward from the centre, dim
        parts["part0"].append(boot_frame(ease(i / 59), None, 1.0))
    for i in range(90):  # loop: a bright wave travels out along the bonds
        parts["part1"].append(boot_frame(1.0, -60 + (maxd + 120) * i / 90, 1.0))
    for i in range(120):  # outro: the whole mark lights up, holds, fades
        if i < 20:
            frame = boot_frame(1.0, -60 + (maxd + 120) * i / 90, 1.0)
        else:
            frame = boot_lit(ease((i - 20) / 20), 1.0 - ease((i - 70) / 50))
        parts["part2"].append(frame)
    with tarfile.open(out_tar, "w") as tf:
        for part, frames in parts.items():
            info = tarfile.TarInfo(part)
            info.type = tarfile.DIRTYPE
            info.mode = 0o755
            tf.addfile(info)
            for n, im in enumerate(frames):
                buf = io.BytesIO()
                im.convert("L").save(buf, "PNG", optimize=True)  # frames are grey; 8-bit keeps the tar small
                info = tarfile.TarInfo(f"{part}/{n:03d}.png")
                info.size = buf.tell()
                info.mode = 0o644
                buf.seek(0)
                tf.addfile(info, buf)
    return {k: len(v) for k, v in parts.items()}


def boot_lit(light, fade):
    cv = Canvas(BW, BH)
    cv.place(BW / 2, BH / 2, BW * 0.62)
    col = mix(DIM, BRIGHT, light)
    col = col[:3] + (round(255 * fade),)
    eye, bonds = G.model()
    for s in eye + bonds:
        cv.shape(s, col)
    return on_black(glow(cv.image(), 10, 0.35 * fade))


# ---- recovery ---------------------------------------------------------------

REC_LIGHT = rgb(G.LIGHT)
REC_TEAL = rgb("#3fb6ba")


def find_logo(im):
    """Bounding box of the old logo: near-white, unsaturated pixels around the
    image centre (the pill outline is purple and the text below is pink)."""
    px = im.convert("RGB").load()
    w, h = im.size
    xs, ys = [], []
    for y in range(int(h * 0.15), int(h * 0.62)):
        for x in range(w):
            r, g, b = px[x, y]
            if min(r, g, b) > 150 and max(r, g, b) - min(r, g, b) < 40:
                xs.append(x)
                ys.append(y)
    # keep the central cluster only (the switch variant has R and F badges at the sides)
    cx = w / 2
    pts = [(x, y) for x, y in zip(xs, ys) if abs(x - cx) < w * 0.17]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def recovery_logo(src, dst):
    im = Image.open(src).convert("RGB")
    x0, y0, x1, y1 = find_logo(im)
    d = ImageDraw.Draw(im)
    pad = max(2, (y1 - y0) // 6)
    d.rectangle((x0 - pad, y0 - pad, x1 + pad, y1 + pad), fill=(0, 0, 0))
    old_w = x1 - x0
    cv = Canvas(im.width, im.height)
    # our mark is wider for its height (2.9:1 against 2.1:1); match the old
    # logo's visual mass by giving it ~15% more width, centred where it was
    cv.place((x0 + x1) / 2, (y0 + y1) / 2, old_w * 1.15)
    eye, bonds = G.model()
    for s in eye + bonds:
        cv.shape(s, REC_LIGHT)
    mark = cv.image()
    im = Image.alpha_composite(im.convert("RGBA"), mark).convert("RGB")
    im.save(dst, optimize=True)
    return (x0, y0, x1, y1)


def recovery_loop(size, frames=30):
    """Install animation, as LineageOS's: the mark outlined in light grey with a
    soft glow, a dashed teal ring turning inside the centre ring, and the side
    and bond-end rings lighting up teal in turn."""
    out = []
    eye, bonds = G.model()
    ends = [s for s in bonds if s[0] == "ring"]
    sides = [s for s in eye if s[0] == "ring" and s[1] != G.CENTRE]
    for i in range(frames):
        t = i / frames
        cv = Canvas(size, size)
        cv.place(size / 2, size / 2, size * 0.8)
        for s in eye + bonds:
            if s[0] == "dot":
                continue  # the centre stays open; the dashed ring turns there
            cv.shape(s, REC_LIGHT)
        # dashed ring inside the centre ring, turning one dash period per loop
        r_in = G.RING_C[0] - G.RING_C[1] / 2 - 5
        for k in range(8):
            a = k * 45 + t * 45
            cv.arc(G.CENTRE, r_in, 2.2, REC_TEAL[:3] + (200,), a, a + 26)
        cv.dot(G.CENTRE, G.DOT_R * 0.55, REC_LIGHT)
        # teal fill pulsing from the side rings out to the bond ends
        for group, phase in ((sides, 0.0), (ends, 0.5)):
            v = 0.5 + 0.5 * math.cos(2 * math.pi * (t - phase))
            for s in group:
                cv.dot(s[1], s[2] - s[3] / 2 - 0.8, REC_TEAL[:3] + (round(90 + 150 * v),))
        out.append(on_black(glow(cv.image(), size / 60, 0.45)))
    return out


# ---- Android vector drawables and Lottie -----------------------------------

def view_for_aspect(aspect, fill=0.92):
    """Viewport around the mark with the given width:height, the mark centred
    and `fill` of the width (drawables sized like the ones they replace)."""
    x0, y0, x1, y1 = G.bbox()
    w = (x1 - x0) / fill
    h = w / aspect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2


def platlogo(eye_col, bond_col):
    """platlogo_lineage.xml shape: a disc with the mark on it (unused by the
    current code, replaced so no old logo remains in the build)."""
    side = 256.0
    x0, y0, x1, y1 = G.bbox()
    k = side * 0.62 / (x1 - x0)
    eye, bonds = G.model()
    paths = "".join(G.vd_path(s, eye_col) for s in eye) + "".join(G.vd_path(s, bond_col) for s in bonds)
    tx = side / 2 - (x0 + x1) / 2 * k
    ty = side / 2 - (y0 + y1) / 2 * k
    return ('<?xml version="1.0" encoding="utf-8"?>\n' + HEADER +
            '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            '    android:width="256dp"\n    android:height="256dp"\n'
            '    android:viewportWidth="256"\n    android:viewportHeight="256">\n'
            '    <path android:fillColor="#ffffff" android:pathData="M0,128a128,128 0 1,0 256,0a128,128 0 1,0 -256,0z"/>\n'
            f'  <group android:translateX="{G.n(tx)}" android:translateY="{G.n(ty)}" '
            f'android:scaleX="{G.n(k)}" android:scaleY="{G.n(k)}">\n' + paths + '  </group>\n</vector>\n')


def lottie(eye_col, bond_col):
    """Welcome animation for SetupWizard: the mark on a 512x260 canvas with the
    same gentle breathing as LineageOS's (opacity 100-90-100, scale 100-104-100
    over 150 frames at 60 fps)."""
    def c(h):
        r, g, b, _ = rgb(h)
        return [r / 255, g / 255, b / 255, 1]

    x0, y0, x1, y1 = G.bbox()
    k = 470 / (x1 - x0)
    tx, ty = 256 - (x0 + x1) / 2 * k, 130 - (y0 + y1) / 2 * k

    def P(pt):
        return [round(pt[0] * k + tx, 3), round(pt[1] * k + ty, 3)]

    def stroke(col, w, cap=2):
        return {"ty": "st", "c": {"a": 0, "k": c(col)}, "o": {"a": 0, "k": 100},
                "w": {"a": 0, "k": round(w * k, 3)}, "lc": cap, "lj": 2, "ml": 4}

    def item(s, col):
        if s[0] in ("ring", "dot"):
            d = 2 * s[2] * k
            el = {"ty": "el", "p": {"a": 0, "k": P(s[1])}, "s": {"a": 0, "k": [round(d, 3)] * 2}, "d": 1}
            paint = stroke(col, s[3], 1) if s[0] == "ring" else {
                "ty": "fl", "c": {"a": 0, "k": c(col)}, "o": {"a": 0, "k": 100}, "r": 1}
            return {"ty": "gr", "it": [el, paint, _tr()]}
        if s[0] == "line":
            pts, ins, outs = [P(s[1]), P(s[2])], [[0, 0], [0, 0]], [[0, 0], [0, 0]]
            w = s[3]
        else:
            # quadratic -> cubic: control points at 2/3 towards the quad control
            p0, p1, p2 = s[1:4]
            c1 = [p0[i] + 2 / 3 * (p1[i] - p0[i]) for i in range(2)]
            c2 = [p2[i] + 2 / 3 * (p1[i] - p2[i]) for i in range(2)]
            a, b = P(p0), P(p2)
            pc1, pc2 = P(c1), P(c2)
            pts = [a, b]
            outs = [[pc1[0] - a[0], pc1[1] - a[1]], [0, 0]]
            ins = [[0, 0], [pc2[0] - b[0], pc2[1] - b[1]]]
            w = s[4]
        sh = {"ty": "sh", "ks": {"a": 0, "k": {"c": False, "v": pts, "i": ins, "o": outs}}}
        return {"ty": "gr", "it": [sh, stroke(col, w), _tr()]}

    eye, bonds = G.model()
    shapes = [item(s, eye_col) for s in eye] + [item(s, bond_col) for s in bonds]
    ez_o, ez_i = {"x": [0.33], "y": [0]}, {"x": [0.67], "y": [1]}
    ez2_o, ez2_i = {"x": [0.33, 0.33], "y": [0, 0]}, {"x": [0.67, 0.67], "y": [1, 1]}
    layer = {
        "ddd": 0, "ind": 1, "ty": 4, "nm": "logo", "sr": 1, "ao": 0, "ip": 0, "op": 150, "st": 0, "bm": 0,
        "ks": {
            "o": {"a": 1, "k": [{"t": 0, "s": [100], "o": ez_o, "i": ez_i},
                                {"t": 75, "s": [90], "o": ez_o, "i": ez_i}, {"t": 150, "s": [100]}]},
            "r": {"a": 0, "k": 0}, "p": {"a": 0, "k": [256, 130]}, "a": {"a": 0, "k": [256, 130]},
            "s": {"a": 1, "k": [{"t": 0, "s": [100, 100], "o": ez2_o, "i": ez2_i},
                                {"t": 75, "s": [104, 104], "o": ez2_o, "i": ez2_i}, {"t": 150, "s": [100, 100]}]},
        },
        "shapes": [{"ty": "gr", "nm": "logoGroup", "it": shapes + [_tr()]}],
    }
    return json.dumps({"v": "5.7.4", "fr": 60, "ip": 0, "op": 150, "w": 512, "h": 260,
                       "nm": "welcome", "ddd": 0, "assets": [], "layers": [layer]},
                      separators=(",", ":")) + "\n"


def _tr():
    return {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]},
            "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}}


# ---- AppSetup launcher icon -----------------------------------------------------

# Adaptive icon layers are 108x108 dp; launchers mask them to a shape that always
# contains the centre circle of radius 33 (the safe zone). The mark sits above an
# install arrow, both inside that circle.
ICON = 108.0
ICON_MARK_W = 54.0
ICON_MARK_CY = 46.0
ICON_ARROW = ((54, 60), (54, 73))      # shaft, top to tip
ICON_HEAD = 6.0                        # chevron arm, dx and dy
ICON_TRAY = ((44, 79), (64, 79))
ICON_STROKE = 2.6
ICON_EYE = "#FFFFFFFF"
ICON_BONDS = "#FFCDEBEC"               # the bonds a light teal on the teal tile


def icon_mark_transform():
    x0, y0, x1, y1 = G.bbox()
    k = ICON_MARK_W / (x1 - x0)
    return k, ICON / 2 - (x0 + x1) / 2 * k, ICON_MARK_CY - (y0 + y1) / 2 * k


def icon_arrow_paths():
    (sx, sy), (tx, ty) = ICON_ARROW
    (ax, ay), (bx, by) = ICON_TRAY
    h = ICON_HEAD
    return [f"M{sx},{sy}L{tx},{ty}", f"M{tx - h},{ty - h}L{tx},{ty}L{tx + h},{ty - h}", f"M{ax},{ay}L{bx},{by}"]


def appsetup_foreground(eye_col, bond_col, arrow_col):
    k, tx, ty = icon_mark_transform()
    eye, bonds = G.model()
    paths = "".join(G.vd_path(s, eye_col) for s in eye) + "".join(G.vd_path(s, bond_col) for s in bonds)
    arrow = "".join(f'  <path android:pathData="{d}" android:strokeColor="{arrow_col}" '
                    f'android:strokeWidth="{ICON_STROKE}" android:strokeLineCap="round" '
                    f'android:strokeLineJoin="round"/>\n' for d in icon_arrow_paths())
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            '    android:width="108dp"\n    android:height="108dp"\n'
            '    android:viewportWidth="108"\n    android:viewportHeight="108">\n'
            f'  <group android:translateX="{tx:.4f}" android:translateY="{ty:.4f}" '
            f'android:scaleX="{k:.6f}" android:scaleY="{k:.6f}">\n' + paths + '  </group>\n'
            + arrow + '</vector>\n')


def appsetup_preview(path, size=432):
    """PNG of the icon as a launcher shows it (circle mask), to check by eye."""
    ss = size * SS / ICON
    im = Image.new("RGBA", (size * SS, size * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((0, 0, size * SS, size * SS), fill=rgb(G.TEAL))
    cv = Canvas(size, size)
    cv.im, cv.d = im, d
    cv.place(ICON / 2 * size / ICON, ICON_MARK_CY * size / ICON, ICON_MARK_W * size / ICON)
    eye, bonds = G.model()
    for s in eye:
        cv.shape(s, rgb(ICON_EYE[3:]))
    for s in bonds:
        cv.shape(s, rgb(ICON_BONDS[3:]))
    w = round(ICON_STROKE * ss)
    (sx, sy), (tx, ty) = ICON_ARROW
    h = ICON_HEAD
    for line in (((sx, sy), (tx, ty)), ((tx - h, ty - h), (tx, ty), (tx + h, ty - h)), ICON_TRAY):
        pts = [(x * ss, y * ss) for x, y in line]
        d.line(pts, fill=(255, 255, 255, 255), width=w, joint="curve")
        for x, y in pts:
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=(255, 255, 255, 255))
    im.resize((size, size), Image.LANCZOS).save(path)


# ---- main ---------------------------------------------------------------------

def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def appsetup(out):
    """AppSetup (device tree, apps/AppSetup): adaptive launcher icon with a
    monochrome layer for themed icons."""
    ap = f"{out}/AppSetup/res"
    write(f"{ap}/mipmap-anydpi/ic_launcher.xml",
          '<?xml version="1.0" encoding="utf-8"?>\n'
          '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
          '    <background android:drawable="@color/ic_launcher_background" />\n'
          '    <foreground android:drawable="@drawable/ic_launcher_foreground" />\n'
          '    <monochrome android:drawable="@drawable/ic_launcher_monochrome" />\n'
          '</adaptive-icon>\n')
    write(f"{ap}/values/ic_launcher_background.xml",
          '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
          f'    <color name="ic_launcher_background">{G.TEAL}</color>\n</resources>\n')
    write(f"{ap}/drawable/ic_launcher_foreground.xml", appsetup_foreground(ICON_EYE, ICON_BONDS, ICON_EYE))
    write(f"{ap}/drawable/ic_launcher_monochrome.xml", appsetup_foreground("#FFFFFFFF", "#FFFFFFFF", "#FFFFFFFF"))
    appsetup_preview(f"{out}/AppSetup-preview.png")


def main(out, src):
    # boot animation
    os.makedirs(f"{out}/vendor_lineage/bootanimation", exist_ok=True)
    print("bootanimation", bootanimation(f"{out}/vendor_lineage/bootanimation/bootanimation.tar"))

    # recovery
    for dpi, loop in (("mdpi", 200), ("hdpi", 300), ("xhdpi", 400), ("xxhdpi", 600), ("xxxhdpi", 800)):
        d = f"{out}/bootable_recovery/res-{dpi}/images"
        os.makedirs(d, exist_ok=True)
        for name in ("logo_image", "logo_image_switch"):
            box = recovery_logo(f"{src}/recovery/res-{dpi}/images/{name}.png", f"{d}/{name}.png")
            print(f"recovery {dpi} {name}: old logo box {box}")
        for n, im in enumerate(recovery_loop(loop)):
            im.save(f"{d}/loop{n:05d}.png", optimize=True)

    # LineageParts: 2:1 box (PlatLogoActivity and the octopus set 2:1 bounds)
    v = view_for_aspect(2.0)
    lp = f"{out}/LineageParts/res"
    write(f"{lp}/drawable/logo_lineage.xml", G.vector(G.TEAL, G.INK, v, 512, 256, HEADER))
    write(f"{lp}/drawable-night/logo_lineage.xml", G.vector(G.TEAL_DARK, G.LIGHT, v, 512, 256, HEADER))
    write(f"{lp}/drawable-nodpi/platlogo_lineage.xml", platlogo(G.TEAL, G.INK))

    # SetupWizard: 512x260 like the old logo.xml and Lottie canvas
    v = view_for_aspect(512 / 260)
    sw = f"{out}/SetupWizard/app/src/main/res"
    write(f"{sw}/drawable/logo.xml", G.vector(G.TEAL, G.INK, v, 512, 260, HEADER))
    write(f"{sw}/drawable-night/logo.xml", G.vector(G.TEAL_DARK, G.LIGHT, v, 512, 260, HEADER))
    write(f"{sw}/raw/lottie_welcome.json", lottie(G.TEAL, G.INK))
    write(f"{sw}/raw-night/lottie_welcome.json", lottie(G.TEAL_DARK, G.LIGHT))

    # Updater: the device card draws lineage_mark_tight with FillWidth and tints
    # it one colour (white on the brand card), so one colour and no margin
    v = G.bbox()
    up = f"{out}/Updater/app/src/main/res"
    write(f"{up}/drawable/lineage_mark_tight.xml",
          G.vector("#FFFFFFFF", "#FFFFFFFF", v, 300, 300 * (v[3] - v[1]) / (v[2] - v[0]), HEADER))

    appsetup(out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
