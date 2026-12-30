"""Find instructions that access ADDR through r13 (SDA base 0x805DA600) or r2 (0x805DFD00).
Usage: sdaref.py DOL ADDR [ADDR...]"""
import struct, sys
sys.argv.pop(0)
path = sys.argv.pop(0)
d = open(path, 'rb').read()
offs = struct.unpack('>18I', d[0:72]); addrs = struct.unpack('>18I', d[72:144]); sizes = struct.unpack('>18I', d[144:216])
BASES = {13: 0x805DA600, 2: 0x805DFD00}
targets = {int(x, 16) for x in sys.argv}

def func_start(words, a, k):
    while k >= 0:
        if (words[k] & 0xFFFF8000) == 0x94218000:
            return a + k * 4
        k -= 1
    return 0

for i in range(7):
    o, a, s = offs[i], addrs[i], sizes[i]
    if not s:
        continue
    w = struct.unpack(f'>{s // 4}I', d[o:o + s])
    for k, v in enumerate(w):
        op = v >> 26
        if op not in (14, 32, 34, 36, 38, 40, 44, 48, 50, 52, 54):  # addi, lwz, lbz, stw, stb, lhz, sth, lfs, lfd, stfs, stfd
            continue
        ra = (v >> 16) & 31
        if ra not in BASES:
            continue
        disp = v & 0xFFFF
        if disp & 0x8000:
            disp -= 0x10000
        ea = (BASES[ra] + disp) & 0xFFFFFFFF
        if ea in targets:
            print(f"{a + k * 4:08X} op{op} r{(v >> 21) & 31} <- {ea:08X} (func {func_start(w, a, k):08X})")
