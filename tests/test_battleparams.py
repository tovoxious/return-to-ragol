"""Enemy stat files (BattleParamEntry*.dat): the online EXP matched to the offline EXP (release 1.1.9c4) and the online
resistances made from the offline ones plus 15% (release 1.2.2c6)."""
import pytest

from ragol.battleparams import (DIFFICULTIES, ENTRY_SIZE, EXP_OFFSET, FILE_SIZE, RESIST_FIELDS, RESIST_SIZE, RESIST_TABLE, SLOTS,
                                exp_at, match_online_exp, match_online_resists, online_resist, resists_at, set_exp, set_resists)


def make_file(exps):
    """A stat file of the real size with one EXP value per (difficulty, slot) from `exps` (default 0) and a marker pattern in
    every other byte, so a stray write anywhere shows up."""
    data = bytearray(FILE_SIZE)
    for i in range(len(data)):
        data[i] = (i * 7 + 3) & 0xFF
    for diff in range(DIFFICULTIES):
        for slot in range(SLOTS):
            set_exp(data, diff, slot, exps.get((diff, slot), 0))
    return bytes(data)


def test_layout_matches_the_real_files():
    assert (DIFFICULTIES, SLOTS, ENTRY_SIZE, EXP_OFFSET) == (4, 0x60, 0x24, 0x1C)
    assert FILE_SIZE == 62976 == 0xF600
    assert DIFFICULTIES * SLOTS * ENTRY_SIZE <= FILE_SIZE  # the stat table is the first part of the file


def test_exp_is_a_little_endian_u32_inside_the_entry():
    data = bytearray(FILE_SIZE)
    set_exp(data, 2, 5, 0x01020304)
    at = (2 * SLOTS + 5) * ENTRY_SIZE + EXP_OFFSET
    assert bytes(data[at:at + 4]) == bytes([4, 3, 2, 1])
    assert exp_at(data, 2, 5) == 0x01020304
    assert exp_at(data, 2, 4) == 0 and exp_at(data, 3, 5) == 0


def test_online_exp_becomes_the_offline_exp_where_both_have_exp():
    solo = make_file({(0, 1): 12, (1, 40): 300, (3, 95): 7})
    online = make_file({(0, 1): 6, (1, 40): 150, (3, 95): 9})  # one online value is even higher than the offline one
    out, report = match_online_exp(solo, online)
    assert (exp_at(out, 0, 1), exp_at(out, 1, 40), exp_at(out, 3, 95)) == (12, 300, 7)
    assert report.changed == 3 and report.left_alone == []


def test_an_entry_that_already_matches_is_not_counted():
    solo = make_file({(0, 1): 12, (2, 2): 5})
    online = make_file({(0, 1): 12, (2, 2): 2})
    _out, report = match_online_exp(solo, online)
    assert report.changed == 1


def test_online_only_enemies_keep_their_exp():
    """Offline slot has no EXP (an empty slot or an enemy that gives none) but the online slot has: nothing to match, the online
    value stays. Measured on the real Episode 2 files: 15 such entries."""
    solo = make_file({(1, 8): 0})
    online = make_file({(1, 8): 58})
    out, report = match_online_exp(solo, online)
    assert exp_at(out, 1, 8) == 58
    assert report.changed == 0
    assert [(e.difficulty, e.slot, e.offline_exp, e.online_exp) for e in report.left_alone] == [(1, 8, 0, 58)]


def test_slots_unused_online_stay_empty():
    """Online slot unused (EXP 0) while the offline one gives EXP: copying would fill a slot no online enemy uses and hide that
    the slots differ, so it is left alone and reported."""
    solo = make_file({(3, 0x48): 100})
    online = make_file({(3, 0x48): 0})
    out, report = match_online_exp(solo, online)
    assert exp_at(out, 3, 0x48) == 0
    assert [(e.difficulty, e.slot, e.offline_exp, e.online_exp) for e in report.left_alone] == [(3, 0x48, 100, 0)]


def test_only_the_exp_bytes_of_changed_entries_differ():
    solo = make_file({(0, 1): 12, (1, 40): 300})
    online = make_file({(0, 1): 6, (1, 40): 150, (2, 7): 9})
    out, _report = match_online_exp(solo, online)
    changed_bytes = [i for i in range(FILE_SIZE) if out[i] != online[i]]
    expected = sorted(((d * SLOTS + s) * ENTRY_SIZE + EXP_OFFSET + k) for d, s in ((0, 1), (1, 40)) for k in range(4))
    assert changed_bytes and set(changed_bytes) <= set(expected)  # a changed value may share a byte with the old one
    assert len(out) == FILE_SIZE
    assert out[0x3600:] == online[0x3600:]  # attack, resistance and movement data follow the stat table untouched


def test_the_inputs_are_not_modified_and_matching_twice_changes_nothing():
    solo = make_file({(0, 1): 12})
    online = make_file({(0, 1): 6})
    before = (solo, online)
    out, _ = match_online_exp(solo, online)
    assert (solo, online) == before
    again, report = match_online_exp(solo, out)
    assert again == out and report.changed == 0


def test_a_file_of_the_wrong_size_is_refused():
    good = make_file({})
    with pytest.raises(ValueError, match="62976"):
        match_online_exp(good, good[:-1])
    with pytest.raises(ValueError, match="62976"):
        match_online_exp(good + b"\0", good)


# --- resistances (release 1.2.2c6) ---

def make_resist_file(resists):
    """A stat file of the real size with the five resistances of each (difficulty, slot) from `resists` (default all 0) and the
    marker pattern in every other byte, including the other fields of each resistance entry."""
    data = bytearray(make_file({}))
    for diff in range(DIFFICULTIES):
        for slot in range(SLOTS):
            set_resists(data, diff, slot, resists.get((diff, slot), (0, 0, 0, 0, 0)))
    return bytes(data)


def test_resist_layout_matches_the_real_files():
    """newserv BattleParamsIndex.hh ResistData: s16 evp bonus, then u16 EFR EIC ETH ELT EDK, then four u32 and an s32 dfp bonus."""
    assert RESIST_FIELDS == ("EFR", "EIC", "ETH", "ELT", "EDK")
    assert (RESIST_TABLE, RESIST_SIZE) == (0x7E00, 0x20)
    assert DIFFICULTIES * SLOTS * ENTRY_SIZE + DIFFICULTIES * SLOTS * 0x30 == RESIST_TABLE  # after the stat and attack tables
    assert RESIST_TABLE + DIFFICULTIES * SLOTS * RESIST_SIZE == 0xAE00  # the movement table follows


def test_resists_are_little_endian_u16_after_the_evp_bonus():
    data = bytearray(FILE_SIZE)
    set_resists(data, 3, 0x0B, (30, 80, 50, 85, 1000))
    at = RESIST_TABLE + (3 * SLOTS + 0x0B) * RESIST_SIZE
    assert bytes(data[at:at + 12]) == bytes([0, 0, 30, 0, 80, 0, 50, 0, 85, 0, 0xE8, 0x03])
    assert resists_at(data, 3, 0x0B) == (30, 80, 50, 85, 1000)
    assert resists_at(data, 3, 0x0A) == (0, 0, 0, 0, 0)


@pytest.mark.parametrize("offline, online", [
    (0, 0), (1, 1), (10, 12), (20, 23), (25, 29), (30, 35), (43, 49), (50, 58), (60, 69), (69, 79),
    (70, 80), (79, 80),  # +15% would pass 80: capped
    (80, 80), (85, 85), (90, 90), (100, 100), (1000, 1000),  # already at or above 80: kept as they are (tovox, 2026-11-16)
])
def test_fire_ice_thunder_and_light_get_15_percent_more_but_never_pass_80(offline, online):
    """Rounded to the nearest whole number, halves up (10 gives 11.5, so 12; 30 gives 34.5, so 35)."""
    for field in ("EFR", "EIC", "ETH", "ELT"):
        assert online_resist(offline, field) == online


@pytest.mark.parametrize("offline, online", [
    (0, 0), (10, 12), (43, 49), (80, 92), (86, 99),
    (87, 100), (90, 100), (99, 100),  # +15% would pass 100: capped
    (100, 100), (1000, 1000),  # already 100 or more: kept as they are
])
def test_dark_gets_15_percent_more_but_never_passes_100_unless_it_already_does(offline, online):
    assert online_resist(offline, "EDK") == online


def test_an_unknown_resist_field_is_refused():
    with pytest.raises(ValueError, match="EVP"):
        online_resist(10, "EVP")


def test_online_resists_come_from_the_offline_ones_even_where_that_lowers_them():
    """tovox's choice of 2026-11-16 ("as written"): the online value is the offline value plus 15%, also where the online file had
    a higher value before (most slots do: Episode 1 Normal slot 0x0A is 33/80/80/80/43 online, 5/50/50/30/43 offline)."""
    solo = make_resist_file({(0, 0x0A): (5, 50, 50, 30, 43), (3, 0x0B): (30, 80, 50, 85, 100), (2, 4): (10, 0, 0, 0, 0)})
    online = make_resist_file({(0, 0x0A): (33, 80, 80, 80, 43), (3, 0x0B): (30, 80, 100, 100, 1000), (2, 4): (10, 0, 0, 0, 0)})
    out, report = match_online_resists(solo, online)
    assert resists_at(out, 0, 0x0A) == (6, 58, 58, 35, 49)
    assert resists_at(out, 3, 0x0B) == (35, 80, 58, 85, 100)  # 85 above 80 and Dark 100 are kept; the online 1000 goes
    assert resists_at(out, 2, 4) == (12, 0, 0, 0, 0)
    assert (report.raised, report.lowered) == (3, 7)  # up: 43 to 49, 30 to 35, 10 to 12; the other seven go down
    assert report.kept_above_cap == 3  # EIC 80, ETH 85 and EDK 100 of (3, 0x0B): at or above the cap, copied as they are
    assert report.left_alone == []


def test_slots_without_offline_resistances_keep_their_online_values():
    """Episode 2 slots 0x34 to 0x39 have no resistances offline but have some online: not the same enemy in both files (like the
    EXP slots left alone), so copying the offline zeros would strip an online enemy's resistances. They are left alone."""
    solo = make_resist_file({})
    online = make_resist_file({(1, 0x34): (20, 30, 40, 50, 60)})
    out, report = match_online_resists(solo, online)
    assert resists_at(out, 1, 0x34) == (20, 30, 40, 50, 60)
    assert report.left_alone == [(1, 0x34)]
    assert (report.raised, report.lowered) == (0, 0)


def test_only_the_five_resist_values_change():
    """The evp bonus before them, the four u32 and the dfp bonus after them, and the rest of the file stay byte for byte."""
    solo = make_resist_file({(0, 1): (10, 20, 30, 40, 50), (3, 0x5F): (70, 0, 0, 0, 90)})
    online = make_resist_file({(0, 1): (99, 99, 99, 99, 99)})
    out, _report = match_online_resists(solo, online)
    allowed = {RESIST_TABLE + (d * SLOTS + s) * RESIST_SIZE + 2 + k for d, s in ((0, 1), (3, 0x5F)) for k in range(10)}
    changed = {i for i in range(FILE_SIZE) if out[i] != online[i]}
    assert changed and changed <= allowed
    assert len(out) == FILE_SIZE


def test_resists_leave_the_exp_alone_and_the_two_changes_can_follow_each_other():
    solo = bytearray(make_resist_file({(0, 1): (10, 20, 30, 40, 50)}))
    online = bytearray(make_resist_file({}))
    set_exp(solo, 0, 1, 12)
    set_exp(online, 0, 1, 6)
    with_exp, _ = match_online_exp(bytes(solo), bytes(online))
    out, _ = match_online_resists(bytes(solo), with_exp)
    assert exp_at(out, 0, 1) == 12 and resists_at(out, 0, 1) == (12, 23, 35, 46, 58)


def test_resist_inputs_are_not_modified_and_matching_twice_changes_nothing():
    solo = make_resist_file({(0, 1): (10, 20, 30, 40, 50)})
    online = make_resist_file({(0, 1): (1, 2, 3, 4, 5)})
    before = (solo, online)
    out, _ = match_online_resists(solo, online)
    assert (solo, online) == before
    again, report = match_online_resists(solo, out)
    assert again == out and (report.raised, report.lowered) == (0, 0)


def test_a_resist_file_of_the_wrong_size_is_refused():
    good = make_resist_file({})
    with pytest.raises(ValueError, match="62976"):
        match_online_resists(good, good[:-1])
    with pytest.raises(ValueError, match="62976"):
        match_online_resists(good + b"\0", good)
