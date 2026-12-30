"""Decoder for PSO GC download quest .gci files (Episodes 1 and 2), for the hunt guide's enemy counts.

Format from newserv (QuestIndex.cc decrypt_download_quest_data_section, SaveFileFormats PSOGCIFileHeader). Each file carries
the key it was saved with (GCI offset 0x5C), so no system file is needed. Found by the Story Flag Fixer session (2026-12-23):
the files of the RtR quests zip leave the last size % 4 bytes unencrypted in every round (the inner checksum is right only
then); newserv's decode-gci ignores the saved key and fails on those files."""
import struct
import zlib


M = 0xFFFFFFFF
class V2:
    def __init__(s, seed):
        s.st = [0] * 0x39; a, b = 1, seed; s.st[0x37] = b
        for v in range(0x15, 0x36 * 0x15 + 1, 0x15): s.st[v % 0x37] = a; a, b = (b - a) & M, a
        for _ in range(5): s.upd()
    def upd(s):
        t = s.st
        for z in range(1, 0x19): t[z] = (t[z] - t[z + 0x1F]) & M
        for z in range(0x19, 0x38): t[z] = (t[z] - t[z - 0x18]) & M
        s.o = 1
    def next(s):
        if s.o == 0x38: s.upd()
        v = s.st[s.o]; s.o += 1; return v
def crypt(d, seed, end, minus=False):
    c, n = V2(seed), len(d) // 4; w = struct.unpack(f"{end}{n}I", d[:n * 4])
    return struct.pack(f"{end}{n}I", *(((c.next() - x) & M) if minus else (x ^ c.next()) for x in w)) + d[n * 4:]
def unshuffle(d, seed):
    c, f, r = V2(seed), list(range(256)), [0] * 256
    for i in range(255, -1, -1):
        k = (((i + 1) & 0xFFFF) * (c.next() >> 16)) >> 16; t = f[k]; f[k] = f[i]; f[i] = t; r[t] = i
    out = bytearray(d)
    for b in range(0, len(d) & ~0xFF, 256):
        for z in range(256): out[b + r[z]] = d[b + z]
    return bytes(out)


def outer_checksum(b):
    return zlib.crc32(bytes(b[0x40:0x2084]) + bytes(4))

def prs_decompress(src):
    o = bytearray(); p = 0; bits = 0; n = 0
    def bit():
        nonlocal p, bits, n
        if n == 0: bits, p, n = src[p], p + 1, 8
        b = bits & 1; bits >>= 1; n -= 1; return b
    while True:
        if bit(): o.append(src[p]); p += 1; continue
        if bit():
            a = src[p] | src[p + 1] << 8; p += 2
            if a == 0: return bytes(o), p
            off, ln = (a >> 3) - 0x2000, a & 7
            if ln == 0: ln = src[p] + 1; p += 1
            else: ln += 2
        else: ln = bit() << 1; ln = (ln | bit()) + 2; off = src[p] - 0x100; p += 1
        for _ in range(ln): o.append(o[off])

def decode_gci(b: bytes) -> tuple[dict, bytes, bytes]:
    """Returns (info, compressed PRS, decompressed)."""
    size, seed = struct.unpack(">I", b[0x2080:0x2084])[0], struct.unpack(">I", b[0x5C:0x60])[0]
    info = {"size": size, "seed": seed, "outer_ok": outer_checksum(b) == struct.unpack(">I", b[0x2084:0x2088])[0]}
    data = b[0x2088:0x2088 + size]
    if not any(data[:8]) and not any(data[12:16]):
        info["plain"] = True; info["dsize"] = struct.unpack("<I", data[8:12])[0]
        prs = data[16:]
    else:
        info["plain"] = False
        x = crypt(unshuffle(data, seed), seed, ">", True)
        x = x[:4] + crypt(x[4:], struct.unpack(">I", x[:4])[0], ">")
        want = struct.unpack(">I", x[4:8])[0]; c = zlib.crc32(x[:4] + bytes(4) + x[8:])
        info["inner_ok"] = c in (want, int.from_bytes(want.to_bytes(4, "big"), "little"))
        info["dsize"], k3 = struct.unpack("<II", x[8:16])
        n3 = len(x) - 16
        prs = crypt(x[16:] + bytes((-n3) % 4), k3, "<")[:n3]  # round 3: tail xored too (newserv pads round 3)
    out, used = prs_decompress(prs)
    info["prs_used"] = used; info["prs_len"] = len(prs); info["out_len"] = len(out)
    return info, prs, out
