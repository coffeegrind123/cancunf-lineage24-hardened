#!/usr/bin/env python3
"""Pack and check CRX3 files (Chromium's signed extension format).

    crx3.py id PUBKEY_DER                  extension ID of a public key
    crx3.py pack KEY_PEM ZIP OUT_CRX       sign ZIP with KEY_PEM into OUT_CRX
    crx3.py verify CRX [EXPECTED_ID]       check the signature, print the ID

Standard library plus the openssl command, so it runs in the build image with
the key on the build volume. Layout (components/crx_file/crx3.proto):

    "Cr24" | u32le 3 | u32le header_len | CrxFileHeader | zip
    CrxFileHeader:  2: AsymmetricKeyProof sha256_with_rsa (1: public_key DER, 2: signature)
                    10000: signed_header_data = SignedData (1: crx_id, 16 bytes)
    signed bytes:   "CRX3 SignedData\\x00" | u32le len(signed_header_data)
                    | signed_header_data | zip
    crx_id:         first 16 bytes of SHA-256(public_key DER); the extension ID
                    is its hex with 0-f written as a-p.
"""
import hashlib
import os
import struct
import subprocess
import sys
import tempfile

MAGIC = b"Cr24"
VERSION = 3
SIGN_CONTEXT = b"CRX3 SignedData\x00"
F_RSA_PROOF = 2
F_SIGNED_HEADER = 10000
F_PROOF_KEY = 1
F_PROOF_SIG = 2
F_CRX_ID = 1


def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def field(num, data):
    return varint(num << 3 | 2) + varint(len(data)) + data


def read_varint(buf, i):
    n = shift = 0
    while True:
        b = buf[i]
        i += 1
        n |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return n, i


def fields(buf):
    """Length-delimited fields of a protobuf message: [(number, bytes)]."""
    out, i = [], 0
    while i < len(buf):
        key, i = read_varint(buf, i)
        if key & 7 != 2:
            raise ValueError(f"unexpected wire type {key & 7}")
        n, i = read_varint(buf, i)
        out.append((key >> 3, buf[i:i + n]))
        i += n
    return out


def crx_id(pub_der):
    return hashlib.sha256(pub_der).digest()[:16]


def ext_id(pub_der):
    return "".join(chr(ord("a") + int(c, 16)) for c in crx_id(pub_der).hex())


def openssl(*args, data=None):
    return subprocess.run(["openssl", *args], input=data, check=True, capture_output=True).stdout


def signed_bytes(signed_header, payload):
    return SIGN_CONTEXT + struct.pack("<I", len(signed_header)) + signed_header + payload


def pack(key_pem, zip_path, out_path):
    pub = openssl("pkey", "-in", key_pem, "-pubout", "-outform", "DER")
    with open(zip_path, "rb") as fh:
        payload = fh.read()
    signed_header = field(F_CRX_ID, crx_id(pub))
    sig = openssl("dgst", "-sha256", "-sign", key_pem, data=signed_bytes(signed_header, payload))
    header = field(F_RSA_PROOF, field(F_PROOF_KEY, pub) + field(F_PROOF_SIG, sig)) \
        + field(F_SIGNED_HEADER, signed_header)
    with open(out_path, "wb") as fh:
        fh.write(MAGIC + struct.pack("<II", VERSION, len(header)) + header + payload)
    return ext_id(pub)


def verify(crx_path, expected=None):
    """Check a CRX the way Chromium does for our case: one RSA proof whose key
    hashes to the crx_id in the signed header, and a valid signature over it.
    Returns (extension ID, zip bytes)."""
    with open(crx_path, "rb") as fh:
        data = fh.read()
    if data[:4] != MAGIC:
        raise ValueError("not a CRX (magic)")
    version, hlen = struct.unpack("<II", data[4:12])
    if version != VERSION:
        raise ValueError(f"CRX version {version}, expected 3")
    header, payload = data[12:12 + hlen], data[12 + hlen:]
    proofs, signed_header = [], None
    for num, val in fields(header):
        if num == F_RSA_PROOF:
            p = dict(fields(val))
            proofs.append((p[F_PROOF_KEY], p[F_PROOF_SIG]))
        elif num == F_SIGNED_HEADER:
            signed_header = val
    if signed_header is None or len(proofs) != 1:
        raise ValueError(f"expected one RSA proof and a signed header, got {len(proofs)} proofs")
    cid = dict(fields(signed_header)).get(F_CRX_ID)
    pub, sig = proofs[0]
    if cid != crx_id(pub):
        raise ValueError("crx_id does not match the public key")
    with tempfile.TemporaryDirectory() as d:
        k, s, m = (os.path.join(d, n) for n in ("pub.der", "sig", "msg"))
        for path, blob in ((k, pub), (s, sig), (m, signed_bytes(signed_header, payload))):
            with open(path, "wb") as fh:
                fh.write(blob)
        r = subprocess.run(["openssl", "dgst", "-sha256", "-keyform", "DER", "-verify", k,
                            "-signature", s, m], capture_output=True)
        if r.returncode != 0:
            raise ValueError("signature does not verify: " + r.stdout.decode() + r.stderr.decode())
    eid = ext_id(pub)
    if expected and eid != expected:
        raise ValueError(f"extension ID {eid}, expected {expected}")
    return eid, payload


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "id" and len(sys.argv) == 3:
        with open(sys.argv[2], "rb") as fh:
            print(ext_id(fh.read()))
    elif cmd == "pack" and len(sys.argv) == 5:
        print(pack(*sys.argv[2:5]))
    elif cmd == "verify" and len(sys.argv) in (3, 4):
        print(verify(*sys.argv[2:])[0])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
