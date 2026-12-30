"""Research only: check a candidate DOL against the Action Replay codes as Dolphin runs them.

Static: every word the kept codes write, at its place or moved, decodes to the same instruction (branch targets mapped).
Dynamic (Unicorn): the same game paths run on (a) the base DOL with the codes applied as Dolphin applies them and (b) the
candidate DOL with no codes, from the same synthetic state; the outcomes (registers, memory, calls) must be equal.
Usage: python tools/re/ar_verify.py <base.dol> <ini> <candidate.dol>
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ar_sim import load_mem, parse_ini, run_code, MEM_BASE  # noqa: E402
from ar_candidate import KEEP, DROP, CAVES, reloc, branch_target, statdisplay_fix, dolphin_writes  # noqa: E402
from ragol.dol import Dol  # noqa: E402
from ragol.emu import Emu, R13  # noqa: E402

BASE, INI, CAND = sys.argv[1], sys.argv[2], sys.argv[3]
fails = 0


def check(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails += 1


# ---------- static ----------
base = Dol.parse(open(BASE, "rb").read())
cand = Dol.parse(open(CAND, "rb").read())
writes = dolphin_writes(INI, BASE)
for name in KEEP:
    ok, n = True, 0
    for a, v in writes[name]:
        na = reloc(a) or a
        w = cand.read_word(na)
        t_ar, t_c = branch_target(v, a), branch_target(w, na)
        if t_ar is not None:
            good = t_c is not None and (reloc(t_ar) or t_ar) == t_c and (v & 0xFC000003 if v >> 26 == 18 else v & 0xFFFF0003) == (w & 0xFC000003 if w >> 26 == 18 else w & 0xFFFF0003)
        elif 0x80005000 <= a < 0x80005194:
            good = statdisplay_fix(v) == w
        else:
            good = v == w
        ok &= good
        n += 1
    check(ok, f"static: {name}: {n} words equal to what Dolphin writes (moved blocks re-aimed)")
for name in DROP:
    touched = [a for a, v in writes[name]]
    check(not touched, f"static: {name} writes nothing in Dolphin (dropped code is already a no-op): {['%08X' % a for a in touched]}")
# nothing else changed
diff = []
bd, cd = base.to_bytes(), cand.to_bytes()
expected = {reloc(a) or a for name in KEEP for a, v in writes[name]}
for s in base.sections:
    for i in range(0, s.size, 4):
        if bd[s.offset + i:s.offset + i + 4] != cd[s.offset + i:s.offset + i + 4] and s.address + i not in expected:
            diff.append(s.address + i)
check(not diff, f"static: no other word of the DOL changed ({len(diff)} unexpected)")


# ---------- dynamic ----------
def mem_ar() -> bytes:
    codes, enabled, *_ = parse_ini(INI)
    mem = load_mem(BASE)
    for name in KEEP:
        run_code(mem, codes[name], [])
    return bytes(mem)


AR_MEM = mem_ar()
CAND_MEM = bytes(load_mem(CAND))


def emu_for(which: str) -> Emu:
    e = Emu()
    e.load(MEM_BASE, AR_MEM if which == "ar" else CAND_MEM)
    return e


def run_both(label, setup, start, stops, traps, observe):
    results = {}
    for which in ("ar", "cand"):
        e = emu_for(which)
        calls = []
        for addr, fn in traps.items():
            e.trap(addr, (lambda a, f: (lambda em: (calls.append(a), f(em))))(addr, fn))
        regs = setup(e)
        e.call(start, regs=regs, stop=stops, max_insns=200000)
        results[which] = (e.pc, observe(e), calls)
    a, c = results["ar"], results["cand"]
    check(a == c, f"dynamic: {label}: {a}" + ("" if a == c else f" vs candidate {c}"))
    return a


nop = lambda e: None  # noqa: E731
ret = lambda v: (lambda e: e.set_reg(3, v))  # noqa: E731
OBJ, TABLE, BUF, HDR, STK = 0x81000000, 0x81100000, 0x81200000, 0x81300000, 0x81600000

# 1. Drop chance check 0x80106680..0x80106690 for Dark Falz (0x2F), Olga Flow (0x4E) and a normal enemy (0x05)
for rt in (0x2F, 0x4E, 0x05):
    def setup(e, rt=rt):
        ptr = 0x81400000
        e.w32(R13 - 0x51A0, ptr)
        e.w32(ptr + 0x1C, TABLE)
        for i in range(0x60):
            e.w8(TABLE + i, 7)  # every DAR 7
        return {28: rt, 3: 50, 29: OBJ}
    run_both(f"DAR check rt {rt:#x} (rand 50, table DAR 7)", setup, 0x80106680, {0x80106690}, {},
             lambda e: (e.reg(0), e.cr0()))

# 2. Dark Falz death: from the hook site 0x8004B710 to 0x8004B714, both values of the flag at r13-0x50B0
for flag in (0, 1):
    def setup(e, flag=flag):
        e.w32(R13 - 0x50B0, flag)
        for off in (0x38, 0x40, 0x370):
            e.w32(OBJ + off, 0xDEAD)
        return {3: OBJ, 31: OBJ}
    run_both(f"Dark Falz death (flag {flag})", setup, 0x8004B710, {0x8004B714},
             {0x800F6B48: nop, 0x8020C5A4: nop},
             lambda e: tuple(hex(e.r32(OBJ + o)) for o in (0x370, 0x38, 0x40)))

# 3. Olga Flow death: from 0x802AB548 to 0x802AB54C
def setup_olga(e):
    for off in (0x38, 0x40, 0x370):
        e.w32(OBJ + off, 0xDEAD)
    return {3: OBJ, 31: OBJ}
run_both("Olga Flow death", setup_olga, 0x802AB548, {0x802AB54C}, {0x800F6B48: nop, 0x8020C5A4: nop},
         lambda e: tuple(hex(e.r32(OBJ + o)) for o in (0x370, 0x38, 0x40)))

# 4. Download quest key: 0x80218430 with a saved key in the quest header, and without one
for saved in (0x12345678, 0):
    def setup(e, saved=saved):
        e.w32(OBJ + 0x2388, HDR)
        e.w32(HDR + 0x1C, saved)
        return {31: OBJ}
    run_both(f"quest key (saved key {saved:#x})", setup, 0x80218430, set(), {0x800FA8A4: ret(0xABC), 0x800FA8C4: ret(0xDEF)},
             lambda e: hex(e.reg(3)))

# 5. Key saver: from 0x801E1858 to 0x801E185C, the quest being saved matches or not
for match in (True, False):
    def setup(e, match=match):
        e.w32(0x80511EDC, 0x55)
        e.w32(OBJ + 0x48, 0x55 if match else 0x66)
        e.w32(HDR + 0x1C, 0)
        return {29: OBJ, 30: HDR}
    run_both(f"quest key saver (match {match})", setup, 0x801E1858, {0x801E185C}, {0x800FA8A4: ret(0xABC)},
             lambda e: (hex(e.r32(HDR + 0x1C)), hex(e.reg(3) - e.reg(1))))

# 6. PRS enabler: 0x800F9648 with the word before the data 0 or not
for word in (0, 1):
    def setup(e, word=word):
        e.w32(BUF - 8, word)
        return {28: BUF}
    run_both(f"quest loader 1 (marker {word})", setup, 0x800F9648, {0x800F964C, 0x800F966C}, {}, lambda e: e.pc)
# and the three loaders that set the key: 0x8021898C, 0x80218F08, 0x80219524
for site, after, skip in ((0x8021898C, 0x80218994, 0x802189F0), (0x80218F08, 0x80218F10, 0x80218F6C), (0x80219524, 0x8021952C, 0x8021956C)):
    for word in (0, 1):
        def setup(e, word=word):
            e.w32(BUF, word)
            e.w32(0x81700000 + 0x60, BUF)  # [r1 + 0x60], r1 = STACK_TOP set by call()
            return {3: 0x777}
        run_both(f"quest loader {site:#x} (first word {word})", setup, site, {after, skip}, {0x80219ED4: nop},
                 lambda e: e.pc)

# 7. Stat Display: the window logic, through the lock-on 'switch to item' hook at 0x80263630
ITEM = 0x81050000
for kind, data01 in (("weapon", 0x0000), ("unit", 0x0103), ("tool", 0x0300)):
    for split in (0, 1):
        def setup(e, data01=data01, split=split):
            e.w16(ITEM + 0xEC, data01)
            e.w32(ITEM + 0xD8, 0x00010042)
            return {4: ITEM, 31: 0x81060000, 3: 0x81070000}
        traps = {0x80263370: nop,                 # TWindowLockOn::update_for_item
                 0x80019690: ret(split),          # is_split_screen
                 0x8022A5F0: ret(0x81080000),     # malloc7
                 0x80255CCC: nop,                 # TWindowHelpItem::init
                 0x80255850: nop,                 # set_displayed_item_by_id
                 0x80244A14: nop}                 # TWindow::close
        run_both(f"item popup: {kind}, split screen {split}", setup, 0x80263630, {0x80263634}, traps,
                 lambda e: (hex(e.r32(0x80005000) | e.r32(0x803C7000)), hex(e.r32(0x81080000 + 0x2C))))

print(f"\n{fails} failure(s)")
sys.exit(1 if fails else 0)
