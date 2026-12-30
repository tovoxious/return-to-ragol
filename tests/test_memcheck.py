import json
import struct

import pytest

from ragol import memmap
from ragol.memcheck import inspect, main

BASE = 0x80000000


def put32(d, addr, v):
    struct.pack_into(">I", d, addr - BASE, v)


def put16(d, addr, v):
    struct.pack_into(">H", d, addr - BASE, v)


def blank():
    return bytearray(0x1800000)


def test_inspect_synthetic():
    d = blank()
    put32(d, 0x805D53A0, 0)
    put32(d, 0x8050EA10, 0x81000000)
    put32(d, 0x81000000 + 0xD00, 0x81100000)
    put16(d, 0x81100000 + 0x1C, 34)
    d[memmap.QUEST_FLAGS - BASE + 0x7E] = 0x80  # Mono flag only
    put32(d, memmap.MARKER, 0x52525043)
    r = inspect(bytes(d))
    assert (r["local_inventory_count"], r["pack_level"], r["capacity"], r["marker_ok"]) == (34, 1, 35, True)
    assert r["pack_flags"] == {"mono": True, "di": False, "tri": False}
    assert r["players"][0] == 0x81000000 and r["local_client_id"] == 0


@pytest.mark.parametrize("bits,level", [(0x00, 0), (0x80, 1), (0xC0, 2), (0xE0, 3), (0x40, 0), (0x60, 0), (0xA0, 1)])
def test_pack_level_counts_flags_in_order_and_stops_at_the_first_clear_one(bits, level):
    d = blank()
    d[memmap.QUEST_FLAGS - BASE + 0x7E] = bits
    r = inspect(bytes(d))
    assert r["pack_level"] == level and r["capacity"] == 30 + 5 * level


def test_missing_pointers_do_not_crash():
    r = inspect(bytes(blank()))
    assert r["local_inventory_count"] is None and r["pack_level"] == 0 and r["marker_ok"] is False
    assert r["pack_flags"] == {"mono": False, "di": False, "tri": False} and len(r["overflow"]) == 4


def test_overflow_records_are_decoded():
    d = blank()
    rec = memmap.OVERFLOW_TABLE + 2 * memmap.OVERFLOW_RECORD_SIZE
    put32(d, rec, 0x5252504B)
    put32(d, rec + 4, 0x32683721)
    d[rec + 8 - BASE] = 2
    for i, code in enumerate(((3, 0x0A, 2), (0, 0x0C, 5))):
        base = rec - BASE + 0x10 + i * 0x1C
        d[base + 8:base + 11] = bytes(code)  # ItemData.data1 starts 8 bytes into a PlayerInventoryItem
    r = inspect(bytes(d))["overflow"]
    assert r[2] == {"magic_ok": True, "creation_timestamp": 0x32683721, "count": 2, "items": ["030a02", "000c05"]}
    assert r[0]["magic_ok"] is False and r[0]["count"] == 0 and r[0]["items"] == []


def test_slot_and_mode_are_reported():
    d = blank()
    put32(d, memmap.CHAR_SLOT, 2)
    put32(d, memmap.IS_ONLINE, 1)
    r = inspect(bytes(d))
    assert r["slot"] == 2 and r["offline"] is True
    put32(d, memmap.IS_ONLINE, 2)
    assert inspect(bytes(d))["offline"] is False


def test_rejects_a_file_that_is_not_a_dump(tmp_path):
    p = tmp_path / "x.raw"
    p.write_bytes(b"123")
    with pytest.raises(ValueError):
        inspect(p.read_bytes())


def test_cli_prints_json(tmp_path, capsys):
    p = tmp_path / "d.raw"
    p.write_bytes(bytes(blank()))
    main([str(p)])
    out = json.loads(capsys.readouterr().out)
    assert out["pack_level"] == 0 and "overflow" in out


@pytest.mark.needs_iso
def test_real_dump_if_present(cfg):
    """tovox's M2 dump after save and reload (git ignored, so optional): slot 0, 14 items, all three packs used."""
    p = cfg.build / "dolphin-user" / "Dump" / "mem1-m2-reload.raw"
    if not p.exists():
        pytest.skip("no M2 dump in build/dolphin-user/Dump")
    r = inspect(p.read_bytes())
    assert r["local_client_id"] == 0 and r["offline"] is True and r["slot"] == 0
    assert r["local_inventory_count"] == 14 and r["pack_level"] == 3 and r["capacity"] == 45 and r["marker_ok"] is True
