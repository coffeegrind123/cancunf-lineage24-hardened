#!/usr/bin/env python3
"""Replace the boot splash in a MediaTek/Motorola logo partition image.

The bootloader (LK) draws frame 0 of the `logo` partition before the kernel
starts. This rewrites only that frame and keeps every other byte layout of the
stock image, measured on cancunf's radio/logo.img and the phone's logo_a:

    0       512-byte MTK header: magic 0x58881688, u32 size, name "logo", ...
    512     u32 count, u32 total, u32 offsets[count] (relative to 512),
            then count zlib streams (level 9), frames 1080x2400 BGRA
    512+R   zero padding up to R = roundup512(total)
            then a 1536-byte Motorola table ("FASTBOOT_UI_SIZE", the
            bootloader menu's sprite names)
    ...     cert1/cert2 trailer (Motorola-PKI image signature), kept as is
    header size field = R + 1536

DO NOT FLASH THE OUTPUT. The trailer no longer matches the changed frame, and
cancunf's LK enforces the logo signature even unlocked (tested 2026-12-20,
build 68): "[SEC] image logo header auth fail. (0x101010)", then an ASSERT
panic and a reboot before the A/B logic runs, so the slot never falls back;
the phone loops on a black screen until fastboot (`fastboot flash logo_a
<backup>`). Kept as the record of the format and for a phone whose LK does
not check the logo: assets/logo/README.md "Bootloader splash".

    logo-img.py check STOCK              repack unchanged; must equal STOCK
    logo-img.py splash STOCK PNG OUT     frame 0 = PNG (1080x2400), others kept
    logo-img.py render IMG OUT.png [N]   write frame N (default 0) as PNG
"""
import struct
import sys
import zlib

HDR = 512
UI_TABLE = 1536
MAGIC = 0x58881688
W, H = 1080, 2400
SMALLEST_PARTITION = 8 * 1024 * 1024  # logo_a; logo_b is 10 MiB


def up512(n):
    return (n + 511) // 512 * 512


def parse(data):
    magic, size = struct.unpack_from("<II", data, 0)
    if magic != MAGIC or data[8:12] != b"logo":
        raise ValueError(f"not an MTK logo image: magic {magic:#x}, name {data[8:12]!r}")
    count, total = struct.unpack_from("<II", data, HDR)
    offs = list(struct.unpack_from(f"<{count}I", data, HDR + 8))
    if offs[0] != 8 + 4 * count:
        raise ValueError(f"unexpected first offset {offs[0]} for {count} frames")
    if size != up512(total) + UI_TABLE:
        raise ValueError(f"header size {size} != roundup512({total}) + {UI_TABLE}: unknown layout")
    ends = offs[1:] + [total]
    frames = [data[HDR + a:HDR + b] for a, b in zip(offs, ends)]
    pad = data[HDR + total:HDR + up512(total)]
    if any(pad):
        raise ValueError("non-zero bytes between the frames and the UI table")
    ui = data[HDR + up512(total):HDR + size]
    if not ui.startswith(b"FASTBOOT_UI_SIZE"):
        raise ValueError(f"no FASTBOOT_UI_SIZE table at {HDR + up512(total)}")
    trailer = data[HDR + size:]
    return dict(header=data[:HDR], frames=frames, ui=ui, trailer=trailer)


def pack(p):
    count = len(p["frames"])
    body = bytearray(struct.pack("<II", count, 0))
    off = 8 + 4 * count
    offs = []
    for f in p["frames"]:
        offs.append(off)
        off += len(f)
    total = off
    struct.pack_into("<I", body, 4, total)
    body += struct.pack(f"<{count}I", *offs)
    for f in p["frames"]:
        body += f
    body += b"\0" * (up512(total) - total)
    body += p["ui"]
    header = bytearray(p["header"])
    struct.pack_into("<I", header, 4, up512(total) + UI_TABLE)
    return bytes(header) + bytes(body) + p["trailer"]


def frame_raw(p, n):
    return zlib.decompress(p["frames"][n])


def main(argv):
    if len(argv) >= 2 and argv[0] == "check":
        stock = open(argv[1], "rb").read()
        again = pack(parse(stock))
        ok = again == stock
        print(f"{argv[1]}: {len(parse(stock)['frames'])} frames, repack identical: {ok}")
        return 0 if ok else 1

    if len(argv) == 4 and argv[0] == "splash":
        from PIL import Image
        stock = open(argv[1], "rb").read()
        p = parse(stock)
        old = frame_raw(p, 0)
        if len(old) != W * H * 4:
            raise ValueError(f"frame 0 is {len(old)} bytes, not {W}x{H} BGRA")
        im = Image.open(argv[2]).convert("RGBA")
        if im.size != (W, H):
            raise ValueError(f"{argv[2]} is {im.size}, not {(W, H)}")
        r, g, b, a = im.split()
        raw = Image.merge("RGBA", (b, g, r, a)).tobytes()
        p["frames"][0] = zlib.compress(raw, 9)
        out = pack(p)
        if len(out) > SMALLEST_PARTITION:
            raise ValueError(f"{len(out)} bytes does not fit the {SMALLEST_PARTITION}-byte logo partition")
        # Read it back: frame 0 is the new picture, every other frame unchanged.
        q = parse(out)
        assert frame_raw(q, 0) == raw
        assert q["frames"][1:] == parse(stock)["frames"][1:]
        assert q["ui"] == p["ui"] and q["trailer"] == p["trailer"]
        open(argv[3], "wb").write(out)
        print(f"{argv[3]}: {len(out)} bytes (stock {len(stock)}), frame 0 {len(p['frames'][0])} bytes compressed")
        return 0

    if len(argv) in (3, 4) and argv[0] == "render":
        from PIL import Image
        p = parse(open(argv[1], "rb").read())
        raw = frame_raw(p, int(argv[3]) if len(argv) == 4 else 0)
        b, g, r, a = Image.frombytes("RGBA", (W, H), raw).split()
        Image.merge("RGB", (r, g, b)).save(argv[2])
        return 0

    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
