"""Decompress ItemPMT.prs (GC v3) and dump the tool table. Usage: pmt_tools.py ItemPMT.prs"""
import struct, sys


def prs_decompress(src: bytes) -> bytes:
    out = bytearray()
    pos = 0
    bits = 0
    nbits = 0

    def bit():
        nonlocal pos, bits, nbits
        if nbits == 0:
            bits = src[pos]
            pos += 1
            nbits = 8
        b = bits & 1
        bits >>= 1
        nbits -= 1
        return b

    while True:
        if bit():
            out.append(src[pos])
            pos += 1
            continue
        if bit():
            w = src[pos] | (src[pos + 1] << 8)
            pos += 2
            if w == 0:
                break
            off = (w >> 3) - 0x2000
            n = w & 7
            if n == 0:
                n = src[pos] + 1
                pos += 1
            else:
                n += 2
        else:
            n = ((bit() << 1) | bit()) + 2
            off = src[pos] - 0x100
            pos += 1
        for _ in range(n):
            out.append(out[off])
    return bytes(out)


if __name__ == '__main__':
    d = prs_decompress(open(sys.argv[1], 'rb').read())
    print('decompressed size', hex(len(d)))
    reloc_off, nreloc, _, _, root = struct.unpack('>5I', d[-0x20:-0x0C])
    print(f'root 0x{root:X} relocs 0x{reloc_off:X} n={nreloc}')
    tool_table = struct.unpack('>I', d[root + 0x0C:root + 0x10])[0]
    weapon_table = struct.unpack('>I', d[root:root + 4])[0]
    # class count: tool table entries run until the next referenced table; print until counts look invalid
    k = 0
    while True:
        cnt, off = struct.unpack('>II', d[tool_table + 8 * k:tool_table + 8 * k + 8])
        if cnt == 0 or cnt > 0x100 or off >= len(d) or k > 0x30:
            break
        ents = []
        for j in range(cnt):
            e = d[off + 0x14 * j: off + 0x14 * (j + 1)]
            iid, typ, skin, amount, tech, cost, flags = struct.unpack('>IHHHHiI', e)
            ents.append(f"{j:02X}:id={iid:03X} t={typ} s={skin} amt={amount} cost={cost} fl={flags:02X}")
        print(f"class {k:02X} count={cnt} @0x{off:X}: " + ' | '.join(ents))
        k += 1
    print('num tool classes', k, 'tool_table @', hex(tool_table))
