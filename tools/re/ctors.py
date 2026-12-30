"""For each constructor that calls BASE_CTOR, report its vtable, type name and selected vtable slots.
Usage: ctors.py DOL BASE_CTOR [SLOT_OFFSETS...]"""
import struct, sys

path, base = sys.argv[1], int(sys.argv[2], 16)
slots = [int(x, 16) for x in sys.argv[3:]] or [0x7C]
d = open(path, 'rb').read()
offs = struct.unpack('>18I', d[0:72]); addrs = struct.unpack('>18I', d[72:144]); sizes = struct.unpack('>18I', d[144:216])
R13 = 0x805DA600

def a2o(x):
    for o, a, s in zip(offs, addrs, sizes):
        if s and a <= x < a + s:
            return o + x - a
    return None

def word(x):
    o = a2o(x)
    return struct.unpack('>I', d[o:o + 4])[0] if o is not None else None

def cstr(x):
    o = a2o(x)
    if o is None:
        return '?'
    return d[o:d.index(b'\0', o)].decode('latin1')

def func_start(x):
    while (word(x) & 0xFFFF8000) != 0x94218000:
        x -= 4
    return x

def callers(target):
    out = []
    for o, a, s in list(zip(offs, addrs, sizes))[:7]:
        if not s:
            continue
        w = struct.unpack(f'>{s // 4}I', d[o:o + s])
        for k, v in enumerate(w):
            if v >> 26 == 18 and v & 1:
                li = v & 0x03FFFFFC
                if li & 0x02000000:
                    li -= 0x04000000
                if (a + k * 4 + li) & 0xFFFFFFFF == target:
                    out.append(func_start(a + k * 4))
    return sorted(set(out))

def describe(ctor):
    vt, name = None, None
    regs = {}
    for k in range(60):
        v = word(ctor + k * 4)
        op = v >> 26
        rd, ra, imm = (v >> 21) & 31, (v >> 16) & 31, v & 0xFFFF
        simm = imm - 0x10000 if imm & 0x8000 else imm
        if op == 15 and ra == 0:
            regs[rd] = imm << 16
        elif op == 14 and ra in regs:
            regs[rd] = (regs[ra] + simm) & 0xFFFFFFFF
        elif op == 36 and simm == 0x18 and rd in regs and vt is None:
            vt = regs[rd]
        elif op == 32 and ra == 13:
            p = word((R13 + simm) & 0xFFFFFFFF)
            if p and name is None:
                name = cstr(p)
        if v == 0x4E800020:
            break
    return vt, name

for c in callers(base):
    vt, name = describe(c)
    s = ' '.join(f"+{sl:X}={word(vt + sl):08X}" for sl in slots) if vt else ''
    print(f"ctor {c:08X} vt {vt or 0:08X} name {name} {s}")
