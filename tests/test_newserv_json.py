import pytest

from ragol.newserv import dumps_for_newserv, loads


def test_hex_literals_become_ints_and_strings_are_untouched():
    text = '{"a": [["1/512", 0x31502, "Jack-O\'-Lantern 0x1F"], ["7/8", 0xA200, "x"]], "b": 12}'
    assert loads(text) == {"a": [["1/512", 0x31502, "Jack-O'-Lantern 0x1F"], ["7/8", 0xA200, "x"]], "b": 12}


def test_escaped_quotes_inside_strings():
    assert loads(r'{"s": "say \"0x10\" now", "n": 0x10}') == {"s": 'say "0x10" now', "n": 16}


def test_plain_json_passes_through():
    assert loads('{"x": [1, 2.5, null, true]}') == {"x": [1, 2.5, None, True]}


def test_dumps_round_trips_and_is_standard_json():
    import json
    data = {"a": [["1/256", 0x31502, "Jack-O'-Lantern"]], "ids": [1, 2]}
    out = dumps_for_newserv(data)
    assert json.loads(out) == data and loads(out) == data
    assert "\n" in out  # indented, diffable
