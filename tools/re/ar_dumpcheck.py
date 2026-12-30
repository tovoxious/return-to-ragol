"""Research only: read Dolphin MRAM dumps for the Action Replay research.

Usage: python tools/re/ar_dumpcheck.py <ini> <release.dol> <candidate.dol> <dump_release_codes_on.raw> [<dump_candidate_codes_off.raw>]
Part 1 (codes on): for every enabled code, does RAM hold what Dolphin's AR engine writes (arsim) or what the code's author meant
          (every write line applied, Gecko reading)? This settles which codes really take effect.
Part 2 (candidate, codes off): every word the candidate changed is in RAM as built, and equals the codes-on RAM (moved blocks
          compared after re-aiming).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ar_sim import load_mem, parse_ini, run_code, MEM_BASE  # noqa: E402
from ar_candidate import KEEP, reloc, statdisplay_fix, branch_target, set_branch  # noqa: E402

ini, rel_dol, cand_dol, dump_a = sys.argv[1:5]
dump_b = sys.argv[5] if len(sys.argv) > 5 else None
VARS = {0x80005000, 0x80005004, 0x803C7000, 0x803C7004}  # Stat Display's window and menu pointers change at run time


def word(buf, a):
    o = a - MEM_BASE
    return int.from_bytes(buf[o:o + 4], "big")


A = open(dump_a, "rb").read()
codes, enabled, *_ = parse_ini(ini)
print("== Part 1: codes on, release image")
for name in enabled:
    sim = load_mem(rel_dol)
    log = []
    run_code(sim, codes[name], log)
    dolphin = {a: v for k, a, v in log if k == "write32"}
    intent = {(a & 0x01FFFFFF) | MEM_BASE: v for a, v in codes[name] if (a >> 24) in (0x04, 0x05)}
    base = load_mem(rel_dol)
    rows = []
    for a, v in sorted(intent.items()):
        ram = word(A, a)
        if a in VARS:
            continue
        rows.append((a, v, ram, word(base, a), a in dolphin))
    applied = sum(1 for a, v, ram, orig, d in rows if ram == v and v != orig)
    not_applied = [(a, v, ram, orig) for a, v, ram, orig, d in rows if ram != v]
    sim_ok = all((ram == v) == d or v == orig for a, v, ram, orig, d in rows)
    print(f"{'MATCHES SIM' if sim_ok else 'DIFFERS FROM SIM'}: {name}: {applied} of {len(rows)} write lines in RAM"
          + (f"; not in RAM: {', '.join(f'{a:08X} (RAM {ram:08X}, disc {orig:08X})' for a, v, ram, orig in not_applied)}" if not_applied else ""))

serial = [word(A, a) for a in (0x804D0158, 0x804D0188, 0x804D01B8, 0x804D01E8)]
print("Lock On Window serial write (Gecko 08 line): " + " ".join(f"{w:08X}" for w in serial)
      + ("  = not applied (disc value 44.0), as the simulation says" if set(serial) == {0x42300000}
         else "  = applied (57.0), the simulation is wrong here" if set(serial) == {0x42640000} else "  = unexpected"))

if dump_b:
    B = open(dump_b, "rb").read()
    C = load_mem(cand_dol)
    R = load_mem(rel_dol)
    print("\n== Part 2: candidate image, codes off")
    changed = [a for a in range(0x80003100, 0x80600000, 4) if word(C, a) != word(R, a)]
    bad = [a for a in changed if a not in VARS and word(B, a) != word(C, a)]
    print(f"{'PASS' if not bad else 'FAIL'}: {len(changed)} changed words of the candidate DOL are in RAM as built"
          + (f"; differ: {', '.join(f'{a:08X} RAM {word(B, a):08X} built {word(C, a):08X}' for a in bad[:20])}" if bad else ""))
    mism = []
    for name in KEEP:
        sim = load_mem(rel_dol)
        log = []
        run_code(sim, codes[name], log)
        for k, a, v in log:
            if k != "write32" or a in VARS:
                continue
            ram_a = word(A, a)
            na = reloc(a) or a
            ram_b = word(B, na)
            exp_b = ram_a
            t = branch_target(ram_a, a)
            if t is not None:
                exp_b = set_branch(ram_a, na, reloc(t) or t)
            if 0x80005000 <= a < 0x80005194:
                exp_b = statdisplay_fix(exp_b)
            if ram_b != exp_b:
                mism.append(f"{name[:30]} {a:08X}->{na:08X} codes-on {ram_a:08X} candidate {ram_b:08X}")
    print(f"{'PASS' if not mism else 'FAIL'}: candidate RAM equals codes-on RAM at every word the kept codes write"
          + ("".join("\n   " + m for m in mism[:30])))
