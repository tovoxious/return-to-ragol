"""Tiny DOL inspection tool.
Usage:
  dol.py DOL info
  dol.py DOL dis ADDR [COUNT]
  dol.py DOL strings REGEX
  dol.py DOL xref ADDR          (lis/addi|ori|lwz... pairs and bl targets that hit ADDR)
  dol.py DOL cmpimm IMM         (cmpwi/cmplwi/li with this immediate, grouped by function start)
"""
import re, struct, sys
import capstone

path, cmd, args = sys.argv[1], sys.argv[2], sys.argv[3:]
data = open(path, 'rb').read()
offs = struct.unpack('>18I', data[0:72])
addrs = struct.unpack('>18I', data[72:144])
sizes = struct.unpack('>18I', data[144:216])
bss_addr, bss_size, entry = struct.unpack('>III', data[216:228])
secs = [(i, o, a, s) for i, (o, a, s) in enumerate(zip(offs, addrs, sizes)) if s]

def a2o(addr):
    for i, o, a, s in secs:
        if a <= addr < a + s:
            return o + (addr - a)
    return None

def read(addr, n):
    o = a2o(addr)
    return data[o:o + n] if o is not None else None

md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN)

def text_secs():
    return [(i, o, a, s) for i, o, a, s in secs if i < 7]

def dis(addr, count):
    code = read(addr, count * 4)
    for k in range(count):
        w = code[k * 4:k * 4 + 4]
        ins = list(md.disasm(w, addr + k * 4))
        txt = f"{ins[0].mnemonic} {ins[0].op_str}" if ins else f".word 0x{w.hex()}"
        print(f"{addr + k * 4:08X}: {w.hex()}  {txt}")

def func_start(addr):
    # walk back to nearest 'stwu r1,-X(r1)'
    a = addr
    while a > 0x80000000:
        w = read(a, 4)
        if w is None:
            return None
        v = struct.unpack('>I', w)[0]
        if (v & 0xFFFF8000) == 0x94218000:
            return a
        a -= 4
    return None

if cmd == 'info':
    for i, o, a, s in secs:
        kind = 'text' if i < 7 else 'data'
        print(f"{kind}{i if i < 7 else i - 7}: file 0x{o:06X} addr 0x{a:08X}-0x{a + s:08X} size 0x{s:X}")
    print(f"bss 0x{bss_addr:08X} size 0x{bss_size:X} entry 0x{entry:08X}")
elif cmd == 'dis':
    dis(int(args[0], 16), int(args[1]) if len(args) > 1 else 40)
elif cmd == 'strings':
    pat = re.compile(args[0].encode())
    for i, o, a, s in secs:
        blob = data[o:o + s]
        for m in re.finditer(rb'[\x20-\x7e]{4,}', blob):
            if pat.search(m.group()):
                print(f"{a + m.start():08X}: {m.group().decode()}")
elif cmd == 'xref':
    target = int(args[0], 16)
    hi, lo = (target + 0x8000) >> 16 & 0xFFFF, target & 0xFFFF
    for i, o, a, s in text_secs():
        words = struct.unpack(f'>{s // 4}I', data[o:o + s])
        for k, v in enumerate(words):
            ad = a + k * 4
            op = v >> 26
            if op == 18 and (v & 1):  # bl
                li = v & 0x03FFFFFC
                if li & 0x02000000:
                    li -= 0x04000000
                if (ad + li) & 0xFFFFFFFF == target:
                    print(f"bl from {ad:08X} (func {func_start(ad) or 0:08X})")
            if op == 15 and (v & 0xFFFF) == hi:  # lis rD, hi
                rd = (v >> 21) & 31
                for j in range(k + 1, min(k + 12, len(words))):
                    w2 = words[j]
                    op2 = w2 >> 26
                    if ((w2 >> 16) & 31) == rd and (w2 & 0xFFFF) == lo and op2 in (14, 24, 32, 34, 36, 38, 40, 44, 48):
                        print(f"ref at {a + j * 4:08X} (func {func_start(a + j * 4) or 0:08X})")
                        break
elif cmd == 'const':
    # lis rD,H then addi/ori rD,rD,L producing VALUE; or a raw 32-bit word equal to VALUE anywhere
    target = int(args[0], 16)
    for i, o, a, s in secs:
        words = struct.unpack(f'>{s // 4}I', data[o:o + s])
        for k, v in enumerate(words):
            if v == target:
                print(f"word at {a + k * 4:08X} (sec {i})")
            if i < 7 and v >> 26 == 15:
                rd, hi = (v >> 21) & 31, v & 0xFFFF
                for j in range(k + 1, min(k + 12, len(words))):
                    w2 = words[j]
                    if (w2 >> 16) & 31 != rd:
                        continue
                    op2, lo = w2 >> 26, w2 & 0xFFFF
                    if op2 == 14:
                        val = ((hi << 16) + (lo - 0x10000 if lo & 0x8000 else lo)) & 0xFFFFFFFF
                    elif op2 == 24:
                        val = (hi << 16) | lo
                    else:
                        continue
                    if val == target:
                        print(f"const at {a + j * 4:08X} (func {func_start(a + j * 4) or 0:08X})")
                    break
elif cmd == 'callers':
    target = int(args[0], 16)
    for i, o, a, s in text_secs():
        words = struct.unpack(f'>{s // 4}I', data[o:o + s])
        for k, v in enumerate(words):
            if v >> 26 == 18:
                li = v & 0x03FFFFFC
                if li & 0x02000000:
                    li -= 0x04000000
                ad = a + k * 4
                if (ad + li) & 0xFFFFFFFF == target:
                    print(f"{'bl' if v & 1 else 'b '} from {ad:08X} (func {func_start(ad) or 0:08X})")
elif cmd == 'cmpimm':
    imm = int(args[0], 0)
    hits = {}
    for i, o, a, s in text_secs():
        words = struct.unpack(f'>{s // 4}I', data[o:o + s])
        for k, v in enumerate(words):
            op = v >> 26
            kind = None
            if op in (10, 11) and (v & 0xFFFF) == imm:
                kind = 'cmplwi' if op == 10 else 'cmpwi'
            elif op == 14 and ((v >> 16) & 31) == 0 and (v & 0xFFFF) == imm:
                kind = 'li'
            if kind:
                ad = a + k * 4
                hits.setdefault(func_start(ad), []).append((ad, kind))
    total = sum(len(v) for v in hits.values())
    print(f"{total} instructions in {len(hits)} functions")
    for f, lst in sorted(hits.items(), key=lambda x: x[0] or 0):
        print(f"func {f or 0:08X}: " + ', '.join(f"{ad:08X}:{k}" for ad, k in lst))
