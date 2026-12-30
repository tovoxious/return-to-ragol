"""Releases built from the previous release (ragol/release.py, our work notes)."""
import pytest

from ragol import release
from ragol.config import RELEASE_BASES
from ragol.gamedata import SECTION_IDS
from ragol.rareset import SECTION_NAMES


def _rare(rate="1/512", code=0x010132, key="GILLCHIC"):
    """A decoded rare table (newserv's shape, Normal mode) where every member has one entry for `key`."""
    return {"Normal": {f"Episode{ep}": {d: {sid: {key: [[rate, code, "ELECTRO FRAME"]], "Box-Forest1": [["1/2", 1, "X"]]}
                                         for sid in SECTION_NAMES} for d in release.DIFFICULTIES} for ep in (1, 2)}}


def _change(**kw):
    base = dict(episode=2, difficulty="Ultimate", enemy="GILLCHIC", item=0x010132, item_name="ELECTRO FRAME",
                section_ids=("Viridia", "Greenill"), old_rate="1/512", new_rate="13/8192")
    return release.DropChange(**{**base, **kw})


def test_storable_rates_have_steps():
    assert release.storable("13/8192") and release.storable("13/4096") and release.storable("1/256")
    assert not release.storable("1/640") and not release.storable("1/320")


def test_apply_drops_changes_only_the_listed_section_ids():
    rare = _rare()
    new, problems = release.apply_drops(rare, [_change()])
    assert problems == []
    ult = new["Normal"]["Episode2"]["Ultimate"]
    assert ult["Viridia"]["GILLCHIC"][0][0] == "13/8192" and ult["Greennill"]["GILLCHIC"][0][0] == "13/8192"  # newserv's spelling
    assert ult["Skyly"]["GILLCHIC"][0][0] == "1/512" and new["Normal"]["Episode1"] == rare["Normal"]["Episode1"]
    assert rare["Normal"]["Episode2"]["Ultimate"]["Viridia"]["GILLCHIC"][0][0] == "1/512"  # the input is not changed


def test_apply_drops_refuses_what_the_base_does_not_hold():
    assert release.apply_drops(_rare(rate="1/256"), [_change()])[1]  # old rate differs
    assert release.apply_drops(_rare(code=0x010133), [_change()])[1]  # another item
    assert release.apply_drops(_rare(), [_change(new_rate="1/640")])[1]  # not storable
    assert release.apply_drops(_rare(key="HILDEBEAR"), [_change(enemy="HILDEBEAR")])[1]  # no known slot in the archive


def test_apply_renames_uses_the_items_own_text_id():
    pmt = {"Items": {"010273": {"ID": 2}, "010274": {"ID": 3}}}
    text = {"collections": [["a", "b", "WHITE RING", "WHITE RING"]]}
    new, problems = release.apply_renames(pmt, text, [release.Rename("010273", "WHITE RING", "ANTI-DARK RING")])
    assert problems == [] and new["collections"][0] == ["a", "b", "ANTI-DARK RING", "WHITE RING"]  # the variant keeps its name
    assert release.apply_renames(pmt, new, [release.Rename("010273", "WHITE RING", "ANTI-DARK RING")])[1]  # applied twice: refused
    assert release.apply_renames(pmt, text, [release.Rename("0102FF", "X", "Y")])[1]


def test_apply_classes_checks_the_name_and_the_old_flags():
    pmt = {"Items": {"007F02": {"ID": 5, "UsabilityFlags": 0xFF}, "007F0A": {"ID": 6, "UsabilityFlags": 0xFF}}}
    names = ["", "", "", "", "", "HOLY RAY", "YASMINKOV 7000V"]
    holy_ray = release.ClassChange("007F02", "HOLY RAY", 0xFF, 0xFA)
    new, problems = release.apply_classes(pmt, names, [holy_ray])
    assert problems == [] and new["Items"]["007F02"]["UsabilityFlags"] == 0xFA and new["Items"]["007F0A"]["UsabilityFlags"] == 0xFF
    assert pmt["Items"]["007F02"]["UsabilityFlags"] == 0xFF  # the input is not changed
    assert release.apply_classes(new, names, [holy_ray])[1]  # applied twice: refused
    assert release.apply_classes(pmt, names, [release.ClassChange("007F02", "SPREAD NEEDLE", 0xFF, 0xFA)])[1]  # another name
    assert release.apply_classes(pmt, names, [release.ClassChange("0070FF", "X", 0xFF, 0xFA)])[1]  # no such item
    assert release.apply_classes(pmt, names, [holy_ray, holy_ray])[1]  # one code twice


def _stat_change(**kw):
    return release.StatChange(**{**dict(code="007F02", name="HOLY RAY", fields=(("ATPMin", 290, 10), ("ATA", 70, 55)), why=""), **kw})


def test_apply_stats_checks_the_name_and_the_old_values():
    pmt = {"Items": {"007F02": {"ID": 1, "ATPMin": 290, "ATPMax": 300, "ATA": 70}, "000100": {"ID": 2, "ATPMin": 290, "ATPMax": 300, "ATA": 70}}}
    names = ["", "HOLY RAY", "SABER"]
    out, problems = release.apply_stats(pmt, names, [_stat_change()])
    assert problems == [] and out["Items"] == {**pmt["Items"], "007F02": {"ID": 1, "ATPMin": 10, "ATPMax": 300, "ATA": 55}}
    assert pmt["Items"]["007F02"]["ATPMin"] == 290  # the input is not changed
    for bad, word in ((_stat_change(name="ANO RIFLE"), "HOLY RAY"), (_stat_change(code="007F99"), "007F99"),
                      (_stat_change(fields=(("ATPMin", 291, 10), ("ATA", 70, 55))), "290"), (_stat_change(fields=(("MaxGrind", 75, 70),)), "MaxGrind")):
        out, problems = release.apply_stats(pmt, names, [bad])
        assert len(problems) == 1 and word in problems[0] and out == pmt, bad
    out, problems = release.apply_stats(pmt, names, [_stat_change(), _stat_change()])
    assert len(problems) == 1 and "twice" in problems[0]


def test_a_stat_change_takes_only_weapon_stats_that_fit(tmp_path):
    path = tmp_path / "x.json"
    for field, new in (("UsabilityFlags", 0), ("ATA", 256), ("MaxGrind", -1), ("ATPMin", 70000)):
        path.write_text('{"release": "9.9.9c9", "base": "1.3.1c8", "stats": [{"code": "007F02", "name": "HOLY RAY", "set": {"%s": [1, %d]}}]}'
                        % (field, new), encoding="utf-8")
        with pytest.raises(release.ReleaseError, match=field):
            release.load_changes("9.9.9c9", path)


def test_the_1_2_3c7_change_list():
    changes = release.load_changes("1.2.3c7")
    assert changes.base == "1.2.2c6" and changes.base in RELEASE_BASES
    assert all(release.storable(c.new_rate) for c in changes.drops)
    el_rappy = [c for c in changes.drops if c.enemy == "RAG_RAPPY"]
    assert {c.episode for c in el_rappy} == {1, 2} and all(c.section_ids == tuple(SECTION_IDS) for c in el_rappy)
    assert [(r.code, r.new_name) for r in changes.renames] == [("010273", "ANTI-DARK RING"), ("01027B", "ANTI-LIGHT RING")]
    assert {(w.weapon, w.level) for w in changes.dol_words} == {("PSYCHO WAND", 27), ("THE SIGH OF A GOD", 20)}


def test_the_1_2_3c7_change_list_carries_the_split_screen_fix():
    code = release.load_changes("1.2.3c7").code
    assert code is not None and len(code.base_section_sha256) == 64 and len(code.section_sha256) == 64
    assert code.base_section_sha256 != code.section_sha256


def _code_dol(real_dol_bytes):
    """The original executable with the current code, as a stand in base (its section is today's build)."""
    import hashlib

    from ragol import memmap
    from ragol.build import code_dol
    from ragol.dol import Dol

    out = code_dol(real_dol_bytes)
    return out, hashlib.sha256(Dol.parse(out).read(memmap.SECTION_BASE, memmap.SECTION_SIZE)).hexdigest()


def test_a_code_change_checks_the_base_section_and_the_built_one(real_dol_bytes):
    dol_bytes, sha = _code_dol(real_dol_bytes)
    same = release.CodeChange(base_section_sha256=sha, section_sha256=sha)
    assert release.code_problems(dol_bytes, same) == [] and release.apply_code(dol_bytes, same) == dol_bytes
    wrong_base = release.code_problems(dol_bytes, release.CodeChange(base_section_sha256="0" * 64, section_sha256=sha))
    assert len(wrong_base) == 1 and "base" in wrong_base[0]
    stale_pin = release.code_problems(dol_bytes, release.CodeChange(base_section_sha256=sha, section_sha256="0" * 64))
    assert len(stale_pin) == 1 and "section_sha256" in stale_pin[0]  # the code changed since the change list was written
    with pytest.raises(release.ReleaseError):
        release.apply_code(dol_bytes, release.CodeChange(base_section_sha256="0" * 64, section_sha256=sha))


@pytest.mark.parametrize("native", [False, True], ids=["Wide", "Native"])
def test_the_1_2_3c7_code_change_fits_both_1_2_2c6_images(cfg, native):
    import hashlib

    from ragol import memmap
    from ragol.dol import Dol
    from ragol.iso import GcIso

    try:
        path = release.base_image(cfg, "1.2.2c6", native)
    except release.ReleaseError as e:
        pytest.skip(str(e))
    code = release.load_changes("1.2.3c7").code
    base = GcIso(path).read("PsoV3.dol")
    assert release.code_problems(base, code) == []
    out = release.apply_code(base, code)
    new, old = Dol.parse(out), Dol.parse(base)
    assert hashlib.sha256(new.read(memmap.SECTION_BASE, memmap.SECTION_SIZE)).hexdigest() == code.section_sha256
    check = Dol.parse(out)
    check.write(memmap.SECTION_BASE, old.read(memmap.SECTION_BASE, memmap.SECTION_SIZE))
    for site in release.code_sites():
        check.write(site, old.read(site, 4))
    assert check.to_bytes() == base  # only our region and the hook branch words change


def test_a_change_list_must_be_for_its_release(tmp_path):
    path = tmp_path / "x.json"
    path.write_text('{"release": "9.9.9c9", "base": "1.2.2c6"}', encoding="utf-8")
    with pytest.raises(release.ReleaseError):
        release.load_changes("1.2.3c7", path)


def test_the_1_3_0c8_change_list():
    changes = release.load_changes("1.3.0c8")
    assert changes.base == "1.2.3c7" and changes.base in RELEASE_BASES and changes.code is None
    assert [(p.address, p.old, p.new) for p in changes.dol_patches] == [(0x8011C91C, 0x2C0302F7, 0x2C030357)]
    assert not changes.drops and not changes.dol_words
    # tovox, 2026-12-05 (R6b): the game's English text spells it GAME MAGAZNE; the S-Rank 007B08 uses the same text entry
    assert [(r.code, r.old_name, r.new_name) for r in changes.renames] == [("008A02", "GAME MAGAZNE", "GAME MAGAZINE")]


def test_the_1_3_1c8_change_list():
    """tovox, 2026-12-06 (GMK found S-Rank needles that non-rangers can equip): every S-Rank follows the classes its type has in
    the original game unless GMK's list names a class; MUSASHI, YAMATO and ASUKA stay as in 1.2.3c7; RED SWORD HUcast and HUcaseal;
    ELYSION, AKIKO'S WOK, H&S25 JUSTICE, CADUCEUS, GOBOOMA'S CLAW and MADAM'S PARASOL the classes of their regular weapon."""
    from ragol import srank
    changes = release.load_changes("1.3.1c8")
    assert changes.base == "1.3.0c8" and changes.base in RELEASE_BASES
    assert not (changes.drops or changes.renames or changes.dol_words or changes.code or changes.s_ranks or changes.boxes
                or changes.dol_patches)
    by_code = {c.code: c for c in changes.classes}
    assert len(by_code) == len(changes.classes) == 41
    assert {"00A507", "00A50A", "00A510", "00700B", "00770F", "007D0F"}.isdisjoint(by_code)  # these stay everyone
    regular = {"008004": 0xBF, "007004": 0xEF, "007C0F": 0xFD}  # MADAM'S PARASOL women, ELYSION no androids, CADUCEUS HU and FO
    assert by_code["007108"].name == "RED SWORD" and by_code["007108"].new == 0xD1  # HUcast and HUcaseal
    for code, c in by_code.items():
        if code in regular:
            assert c.new == regular[code], code
        elif code != "007108":
            assert c.old == 0xFF and c.new == srank.ORIGINAL_TYPE_CLASSES[srank.S_RANK_TYPES[int(code[2:4], 16)]], code
    assert {srank.S_RANK_TYPES[int(c[2:4], 16)] for c in by_code if c not in regular} == {
        "NEEDLE", "SHOT", "AUTO-RIFLE", "LAUNCHER", "SWORD", "DAGGER", "KATANA", "SWORDS", "CANE", "ROD", "WAND"}


def test_the_1_3_2c8_change_list():
    """tovox, 2026-12-18: only the named S-Ranks and PARTISAN can be equipped."""
    from ragol import srank
    changes = release.load_changes("1.3.2c8")
    assert changes.base == "1.3.1c8" and changes.base in RELEASE_BASES
    assert not (changes.drops or changes.renames or changes.dol_words or changes.code or changes.s_ranks or changes.boxes or changes.classes)
    assert changes.s_rank_rule == srank.SRankRule(open_types=("PARTISAN",), named=97, closed=396, changed=330,
                                                  why="tovox, 2026-12-18: only the named S-Ranks and PARTISAN can be equipped")
    # GMK, 2026-12-19: every S-Rank needle gets ANO RIFLE's damage and grind (ATP 10, +70) and ATA 55
    assert [c.name for c in changes.stats] == ["HOLY RAY", "SPREAD NEEDLE", "YASMINKOV 7000V", "BRINGER'S RIFLE", "ANO RIFLE"]
    assert all(c.code.startswith("007F") for c in changes.stats)
    assert {f: {new for c in changes.stats for g, _, new in c.fields if g == f} for f in ("ATPMin", "ATPMax", "MaxGrind", "ATA")} == {
        "ATPMin": {10}, "ATPMax": {10}, "MaxGrind": {70}, "ATA": {55}}


def test_an_s_rank_rule_with_an_unknown_type_is_refused(tmp_path):
    path = tmp_path / "x.json"
    path.write_text('{"release": "9.9.9c9", "base": "1.3.1c8", "s_rank_rule": '
                    '{"open_types": ["PARTIZAN"], "named": 97, "closed": 396, "changed": 330}}', encoding="utf-8")
    with pytest.raises(release.ReleaseError, match="PARTIZAN"):
        release.load_changes("9.9.9c9", path)


def test_dol_patches_check_the_old_word_and_change_only_their_word(real_dol_bytes):
    from ragol.dol import Dol
    patch = release.DolPatch(address=0x8011C91C, old=0x2C0302F7, new=0x2C030357)
    assert release.dol_patch_problems(real_dol_bytes, [patch]) == []
    out = release.apply_dol_patches(real_dol_bytes, [patch])
    assert Dol.parse(out).read_word(0x8011C91C) == 0x2C030357
    back = Dol.parse(out)
    back.write(0x8011C91C, (0x2C0302F7).to_bytes(4, "big"))
    assert back.to_bytes() == real_dol_bytes
    wrong = release.DolPatch(address=0x8011C91C, old=0x2C0302F8, new=0x2C030357)
    assert len(release.dol_patch_problems(real_dol_bytes, [wrong])) == 1
    with pytest.raises(release.ReleaseError):
        release.apply_dol_patches(real_dol_bytes, [wrong])


def _patch_list(tmp_path, *discs):
    import json
    path = tmp_path / "x.json"
    patches = [{"address": f"{0x80000000 + 4 * i:#x}", "old": "0x1", "new": "0x2", **({"disc": d} if d else {})}
               for i, d in enumerate(discs)]
    path.write_text(json.dumps({"release": "9.9.9c9", "base": "1.3.3c8", "dol_patches": patches}), encoding="utf-8")
    return path


def test_a_dol_patch_can_be_for_one_disc_only(tmp_path):
    """Since 1.3.4c8 a patch may name its disc ("Wide" or "Native"); a patch without one is for both, as before."""
    patches = release.load_changes("9.9.9c9", _patch_list(tmp_path, None, "Wide", "Native")).dol_patches
    assert [p.disc for p in patches] == [None, "Wide", "Native"]
    assert [p.address for p in release.disc_patches(patches, native=False)] == [0x80000000, 0x80000004]
    assert [p.address for p in release.disc_patches(patches, native=True)] == [0x80000000, 0x80000008]


def test_a_dol_patch_for_an_unknown_disc_is_refused(tmp_path):
    with pytest.raises(release.ReleaseError, match="Widescreen"):
        release.load_changes("9.9.9c9", _patch_list(tmp_path, "Widescreen"))


SERVER_HOST = 0x8043EDA0  # join_lobby_game04_server_host, 7 words (docs/research/game-program.md "Server name")
BANK_AMOUNT_STORE = 0x804F41A4  # GMK's Widescreen bank stacking fix: stw r0, amount(r31) (game-program.md "Bank deposit amount")
QUEST_TALK_HOOK = 0x801F58BC  # run_task__12TQuestThreadFv; GMK's held button check at 0x804F3D78 (game-program.md "Faster quest talk")
MOVEMENT = (0x801CEDF0, 0x801CFCE0)  # apply_movement_if_ready__10TObjPlayerFv, update_combat_stats__10TObjPlayerFv


def test_the_1_3_4c8_change_list():
    """tovox, 2026-12-29: one fix release for both discs. Widescreen: the bank no longer damages the 31st item of the deposit
    list, and the server name is ragol.org as on Native. Native: holding a button moves quest talk on, as on Widescreen."""
    changes = release.load_changes("1.3.4c8")
    assert changes.base == "1.3.3c8" and changes.base in RELEASE_BASES
    assert not (changes.drops or changes.renames or changes.dol_words or changes.code or changes.s_ranks or changes.boxes
                or changes.classes or changes.s_rank_rule or changes.stats or changes.s_rank_balance or changes.text_entries
                or changes.texts)
    wide = {p.address: p for p in changes.dol_patches if p.disc == "Wide"}
    native = {p.address: p for p in changes.dol_patches if p.disc == "Native"}
    assert len(wide) + len(native) == len(changes.dol_patches)  # every word is for one disc
    # the amount field our 45 entry deposit window moved from 0x378 to 0x51C (asm/hooks.toml, tools/re/fieldshift.py)
    assert (wide[BANK_AMOUNT_STORE].old, wide[BANK_AMOUNT_STORE].new) == (0x901F0378, 0x901F051C)
    host = [SERVER_HOST + 4 * i for i in range(7)]
    assert set(wide) == {BANK_AMOUNT_STORE, *host}
    assert b"".join(wide[a].old.to_bytes(4, "big") for a in host) == b"game04.st-pso.games.sega.net"
    assert b"".join(wide[a].new.to_bytes(4, "big") for a in host) == b"ragol.org".ljust(28, b"\0")
    # tovox, 2026-12-29, after R10: Native also gets the Widescreen disc's Movement and Decoction patches (game-program.md "Decoction and
    # Movement on Native"): the two Movement branches and the 43 Decoction words
    assert set(native) == {QUEST_TALK_HOOK, *range(0x804F3D78, 0x804F3D9C, 4), *MOVEMENT, *range(0x80353220, 0x803532CC, 4)}
    assert (native[QUEST_TALK_HOOK].old, native[QUEST_TALK_HOOK].new) == (0x41820234, 0x482FE4BC)  # beq skip -> b 0x804F3D78
    # newserv Movement.s for 3OE2: b +0x0C and b +0x14 over a ble and a beq
    assert [(native[a].old, native[a].new) for a in MOVEMENT] == [(0x4081000C, 0x4800000C), (0x41820014, 0x48000014)]
    assert native[0x80353220].new == 0x880300EE and native[0x80353224].new == 0x2800000B  # lbz r0, 0xEE(r3); cmplwi r0, 11 (Decoction)


def test_the_1_3_4c8_words_come_from_the_other_disc(cfg):
    """The ragol.org name is the 1.3.3c8 Native disc's and the quest talk code the 1.3.3c8 Widescreen disc's, word for word."""
    from ragol.dol import Dol
    from ragol.iso import GcIso
    discs = {d: Dol.parse(GcIso(_base_or_skip(cfg, "1.3.3c8", d == "Native")).read("PsoV3.dol")) for d in ("Wide", "Native")}
    for p in release.load_changes("1.3.4c8").dol_patches:
        assert discs[p.disc].read_word(p.address) == p.old, hex(p.address)
        if p.address != BANK_AMOUNT_STORE:
            other = discs["Native" if p.disc == "Wide" else "Wide"]
            assert other.read_word(p.address) == p.new, hex(p.address)


def _changed_words(old: bytes, new: bytes) -> set[int]:
    from ragol.dol import Dol
    a, b = Dol.parse(old), Dol.parse(new)
    assert [(s.address, s.size) for s in a.sections] == [(s.address, s.size) for s in b.sections]
    return {s.address + i for s in a.sections for i in range(0, s.size, 4)
            if a.read(s.address + i, 4) != b.read(s.address + i, 4)}


@pytest.mark.parametrize("native", [False, True], ids=["Wide", "Native"])
def test_the_1_3_4c8_plan_changes_only_its_discs_words(cfg, native, tmp_path):
    from ragol.iso import GcIso
    from ragol.newserv import Newserv
    base = GcIso(_base_or_skip(cfg, "1.3.3c8", native))
    changes = release.load_changes("1.3.4c8")
    p = release.plan(changes, base, release._Decoder(Newserv(cfg.newserv), tmp_path), native=native)
    assert set(p.files) == {"PsoV3.dol"}
    mine = [pt for pt in changes.dol_patches if pt.disc == ("Native" if native else "Wide")]
    assert _changed_words(base.read("PsoV3.dol"), p.files["PsoV3.dol"]) == {pt.address for pt in mine}
    assert sum(line.startswith("PsoV3.dol 0x") for line in p.summary) == len(mine)


def _base_or_skip(cfg, release_name, native):
    try:
        return release.base_image(cfg, release_name, native)
    except release.ReleaseError as e:
        pytest.skip(str(e))


@pytest.mark.parametrize("native", [False, True], ids=["Wide", "Native"])
def test_the_1_3_0c8_plan_on_the_1_2_3c7_images(cfg, native, tmp_path):
    from ragol.iso import GcIso
    from ragol.newserv import Newserv
    path = _base_or_skip(cfg, "1.2.3c7", native)
    dec = release._Decoder(Newserv(cfg.newserv), tmp_path)
    p = release.plan(release.load_changes("1.3.0c8"), GcIso(path), dec)
    texts = {f"{lang}.{ext}" for lang in ("TextJapanese", "TextEnglish", "TextGerman", "TextFrench", "TextSpanish") for ext in ("pr2", "pr3")}
    assert set(p.files) == {"ItemPMT.prs", "PsoV3.dol"} | texts
    assert dec.pmt(p.files["ItemPMT.prs"], "back") == p.pmt  # newserv keeps every planned value
    assert len(p.pmt["StarValues"]) == 708 and [len(t) for t in p.pmt["UnwrapTables"]] == [63, 61, 53]
    (tmp_path / "n.prs").write_bytes(p.files["ItemPMT.prs"])
    size = Newserv(cfg.newserv).prs_size(tmp_path / "n.prs")
    assert release.ITEMPMT_MAX_SIZE is None or size <= release.ITEMPMT_MAX_SIZE
    assert sum(line.startswith("00") for line in p.summary) == 103
    assert any(line.startswith("007104 SWORD to DRAGON SLAYER (from 000207): TP Recovery + Burning, all classes, ATP 500")
               for line in p.summary)


@pytest.mark.parametrize("native", [False, True], ids=["Wide", "Native"])
def test_the_1_3_1c8_plan_changes_only_class_flags(cfg, native, tmp_path):
    from ragol.iso import GcIso
    from ragol.newserv import Newserv
    path = _base_or_skip(cfg, "1.3.0c8", native)
    dec = release._Decoder(Newserv(cfg.newserv), tmp_path)
    base = GcIso(path)
    changes = release.load_changes("1.3.1c8")
    p = release.plan(changes, base, dec)
    assert set(p.files) == {"ItemPMT.prs"}
    assert dec.pmt(p.files["ItemPMT.prs"], "back") == p.pmt
    old = dec.pmt(base.read("ItemPMT.prs"), "old")
    want = {c.code: c.new for c in changes.classes}
    for code, row in old["Items"].items():
        new = p.pmt["Items"][code]
        if code in want:
            assert new == {**row, "UsabilityFlags": want[code]}, code
        else:
            assert new == row, code
    assert {k for k in old if old[k] != p.pmt[k]} == {"Items"}


@pytest.mark.parametrize("native", [False, True], ids=["Wide", "Native"])
def test_the_1_3_2c8_plan_changes_only_flags_and_the_name_code(cfg, native, tmp_path):
    from ragol import srank
    from ragol.dol import Dol
    from ragol.iso import GcIso
    from ragol.newserv import Newserv
    path = _base_or_skip(cfg, "1.3.1c8", native)
    dec = release._Decoder(Newserv(cfg.newserv), tmp_path)
    base = GcIso(path)
    p = release.plan(release.load_changes("1.3.2c8"), base, dec)
    assert set(p.files) == {"ItemPMT.prs", "PsoV3.dol"}
    assert dec.pmt(p.files["ItemPMT.prs"], "back") == p.pmt  # newserv keeps every planned value
    old = dec.pmt(base.read("ItemPMT.prs"), "old")
    assert {k for k in old if old[k] != p.pmt[k]} == {"Items"} and set(old["Items"]) == set(p.pmt["Items"])
    changed = {c: (row, p.pmt["Items"][c]) for c, row in old["Items"].items() if p.pmt["Items"][c] != row}
    needles = {"007F02", "007F03", "007F0A", "007F0D", "007F10"}
    assert len(changed) == 330 + 5 and needles <= set(changed)
    assert all(srank.is_s_rank(c) and before["UsabilityFlags"] and after == {**before, "UsabilityFlags": 0}
               for c, (before, after) in changed.items() if c not in needles)
    for c in needles:  # the damage and the grind of ANO RIFLE (007F10) in the base, ATA 55, nothing else
        assert p.pmt["Items"][c] == {**old["Items"][c], "ATPMin": 10, "ATPMax": 10, "MaxGrind": 70, "ATA": 55}, c
    assert (old["Items"]["007F10"]["ATPMin"], old["Items"]["007F10"]["ATPMax"], old["Items"]["007F10"]["MaxGrind"]) == (10, 10, 70)
    s_ranks = {c: r for c, r in p.pmt["Items"].items() if srank.is_s_rank(c)}
    usable = {c for c, r in s_ranks.items() if r["UsabilityFlags"]}
    partisans = {f"0073{sub:02X}" for sub in range(17)}
    assert len(s_ranks) == 510 and usable == srank.event_box_s_ranks(old) | partisans and len(usable) == 97 + 17
    assert all(s_ranks[c]["UsabilityFlags"] == 0xFF for c in partisans)
    before, after = Dol.parse(base.read("PsoV3.dol")), p.dol
    words = range(0x8010E678, 0x8010E718, 4)
    new = Dol.parse(after)
    assert all(new.read_word(a) != before.read_word(a) for a in words)
    for a in words:  # with those 40 words put back it is the base's executable byte for byte
        new.write(a, before.read(a, 4))
    assert new.to_bytes() == base.read("PsoV3.dol")


def test_plan_lists_every_s_rank_mismatch_and_writes_nothing(cfg, tmp_path):
    import dataclasses

    from ragol.iso import GcIso
    from ragol.newserv import Newserv
    path = _base_or_skip(cfg, "1.2.3c7", False)
    changes = release.load_changes("1.3.0c8")
    entries = list(changes.s_ranks.entries)
    entries[0] = dataclasses.replace(entries[0], now="NOT ELYSION")
    entries[1] = dataclasses.replace(entries[1], now="NOT KALADBOLG")
    wrong = dataclasses.replace(changes, s_ranks=dataclasses.replace(changes.s_ranks, entries=tuple(entries)))
    with pytest.raises(release.ReleaseError) as err:
        release.plan(wrong, GcIso(path), release._Decoder(Newserv(cfg.newserv), tmp_path))
    assert "007004" in str(err.value) and "007007" in str(err.value)
    assert not list(tmp_path.glob("new.*"))  # nothing encoded


