"""How many enemies one shot of a launcher hits, run on the real executables (release 1.3.3c8 and the one before).

0x8011EB84 makes a gun's shot: it takes the weapon's reach entry for the attack (0x8011CB18: WeaponRanges and RangedSpecials of
ItemPMT), fills in the shot and lets the weapon's class finish it (vtable +0xEC). The launcher classes write 4 hits, whatever the
table says: the shot hits its target and goes on through the enemies in a line behind it, up to 4 in all, with every attack. The
table's 1 is the one enemy a launcher aims at. That is how launchers are meant to work, S-Ranks too (GMK, 2026-12-23)."""
import struct

import pytest

from ragol import release
from ragol.dol import Dol
from ragol.emu import Emu

MAKE_SHOT, ADD_SHOT, SHOT_HITS_ENEMIES = 0x8011EB84, 0x802E4454, 0x802E3AF4
S_RANK_LAUNCHER, PHOTON_LAUNCHER = 0x804F28E0, 0x804E24F0  # the class tables (vtables)
ITEM, OWNER, ROOT, RANGES, SPECIALS, LIST, POS, SHOT, ENEMIES = (0x81000000 + 0x10000 * i for i in range(9))
NORMAL, HEAVY, SPECIAL = 0, 1, 2
GUILTY_LIGHT, RED_SCORPIO = "A602", "A60C"


@pytest.fixture(scope="module", params=[False, True], ids=["Wide", "Native"])
def files(cfg, request, tmp_path_factory):
    """(PsoV3.dol of 1.3.2c8, the same with the change list's word patches, the release's ItemPMT)."""
    from ragol.iso import GcIso
    from ragol.newserv import Newserv
    changes = release.load_changes("1.3.3c8")
    try:
        path = release.base_image(cfg, changes.base, request.param)
    except release.ReleaseError as e:
        pytest.skip(str(e))
    iso = GcIso(path)
    base = iso.read("PsoV3.dol")
    pmt = release.plan(changes, iso, release._Decoder(Newserv(cfg.newserv), tmp_path_factory.mktemp("launcher"))).pmt
    return base, release.apply_dol_patches(base, changes.dol_patches), pmt


def shot_hits(dol, pmt, code, attack, vtable=S_RANK_LAUNCHER):
    """The number of hits the game gives the shot of weapon `code` (group and sub-ID) for this attack."""
    e, made = Emu(), []
    e.load_dol(Dol.parse(dol))
    e.set_reg("msr", 0x2000)  # floating point on
    e.w32(ITEM + 0x18, vtable)
    e.w32(ITEM + 0xF0, OWNER)
    e.w32(0x805DA600 - 0x510C, ROOT)  # the loaded ItemPMT
    e.w32(ROOT + 0x1C, RANGES)
    e.w32(ROOT + 0x58, SPECIALS)
    for i, r in enumerate(pmt["WeaponRanges"]):
        e.load(RANGES + 0x14 * i, struct.pack(">ffIII", *(r[f"UnknownA{k}"] for k in range(1, 6))))
    rows = pmt["RangedSpecials"]
    e.w32(SPECIALS, len(rows))
    e.w32(SPECIALS + 4, LIST)
    e.load(LIST, b"".join(bytes([r["Data1_1"], r["Data1_2"], r["WeaponRangeIndex"], r["UnknownA1"]]) for r in rows))
    for address, value in ((0x8011F6C4, 1), (0x801210D0, attack), (0x8001972C, int(code[:2], 16)), (0x8010B734, int(code[2:], 16)),
                           (0x8011E7E4, 1), (0x8011E56C, 0), (0x801210F4, 0), (0x8011ED74, 0), (0x8011E4D8, 0), (0x8011E484, 0),
                           (0x80120304, 0)):
        e.trap(address, lambda em, v=value: em.set_reg(3, v))
    e.trap(ADD_SHOT, lambda em: made.append(em.r32(em.reg(4) + 0x10)))
    e.call(MAKE_SHOT, ITEM, POS, 0, 0, regs={28: 0xDEAD0000})
    assert len(made) == 1
    return made[0]


def enemies_hit(dol, hits, enemies=12):
    """How many of `enemies` in its path a shot with that many hits really hits."""
    e, hit = Emu(), []
    e.load_dol(Dol.parse(dol))
    table = SHOT + 0x1000
    e.w32(SHOT + 0x18, table)
    e.w32(table + 0x18, 0x80003200)  # what a hit does: stands in for 0x802E3C4C
    e.w32(SHOT + 0xA4, hits)
    for i in range(enemies):
        at = ENEMIES + 0x100 * i
        e.w32(at, at + 0x20)  # the enemy, then the body part it was hit on
        e.w32(at + 0x20 + 0xA4, at + 0xE0)
    gone = []
    e.trap(0x80003200, lambda em: hit.append(em.reg(4)))
    e.trap(0x80019A50, lambda em: gone.append(1))
    e.trap(0x802E4B80, lambda em: em.set_reg(3, enemies))
    e.trap(0x802E4B88, lambda em: em.set_reg(3, ENEMIES + 0x100 * em.reg(3)))
    for address, value in ((0x8015472C, 0), (0x8015431C, 0), (0x800195B0, 7), (0x801B0EE8, 1), (0x800195A4, 0), (0x80019570, 1)):
        e.trap(address, lambda em, v=value: em.set_reg(3, v))
    e.call(SHOT_HITS_ENEMIES, SHOT)
    assert len(set(hit)) == len(hit)
    return len(hit)


@pytest.mark.parametrize("code,vtable", [(GUILTY_LIGHT, S_RANK_LAUNCHER), (RED_SCORPIO, S_RANK_LAUNCHER), ("8B00", PHOTON_LAUNCHER)])
@pytest.mark.parametrize("attack", [NORMAL, HEAVY, SPECIAL])
def test_every_launcher_shot_goes_through_four_enemies(files, code, vtable, attack):
    """The item table gives 1 (12 for GUILTY LIGHT's special), the shot has 4 hits, before and in 1.3.3c8."""
    base, new, pmt = files
    assert shot_hits(base, pmt, code, attack, vtable) == shot_hits(new, pmt, code, attack, vtable) == 4


def test_a_shot_stops_after_its_hits_and_remembers_eight_enemies(files):
    """The shot keeps a list of 8 enemies it hit, so more hits than that would change nothing."""
    _, new, _ = files
    assert [enemies_hit(new, n) for n in (1, 4, 12)] == [1, 4, 8]
