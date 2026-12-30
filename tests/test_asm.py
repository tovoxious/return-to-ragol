import pytest
from capstone import CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN, Cs

from ragol.asm import AsmError, assemble


def test_registers():
    assert assemble("li r3, 30\nblr", 0x80006000).hex() == "3860001e4e800020"


def test_absolute_branch():
    assert assemble("b 0x801b7f50", 0x80006C00).hex() == "481b1350"


def test_ha_l():
    assert assemble("lis r4, {X@ha}\nlwz r4, {X@l}(r4)", 0x80006000, {"X": 0x805D5F64}).hex() == "3c80805d80845f64"


def test_h_lu():
    assert assemble("lis r12, {X@h}\nori r12, r12, {X@lu}", 0x80006000, {"X": 0x8011626C}).hex() == "3d808011618c626c"


def test_data_only():
    assert assemble(".long 0x9421ffe0", 0x80006000).hex() == "9421ffe0"


def test_unknown_symbol():
    with pytest.raises(KeyError):
        assemble("b {NOPE}", 0x80006000)


def test_ha_rounds_up_when_low_half_is_negative():
    # 0x805D9964: low half 0x9964 is negative as a signed 16 bit value, so @ha must be 0x805E
    out = assemble("lis r4, {X@ha}\nlwz r4, {X@l}(r4)", 0x80006000, {"X": 0x805D9964})
    assert out.hex() == "3c80805e80849964"


def test_plain_symbol_is_hex_and_comments_are_dropped():
    out = assemble("bl {F}   # call it\n# whole line comment\nblr", 0x80006000, {"F": 0x801B7F4C})
    assert out.hex() == "481b1f4d4e800020"


def test_sp_and_labels_and_condition_branches():
    src = "stwu sp, -32(sp)\ncmpwi r3, 0\nbeq done\nli r3, 1\ndone:\naddi sp, sp, 32\nblr"
    out = assemble(src, 0x80006000)
    assert len(out) == 24 and out[:4].hex() == "9421ffe0" and out[8:12].hex() == "41820008"


def test_register_names_inside_other_words_are_left_alone():
    out = assemble("carry_r3:\nbr3_ok:\nli r3, 1\nb carry_r3", 0x80006000)
    assert out.hex() == "38600001" "4bfffffc"


def test_empty_source_raises():
    with pytest.raises(AsmError):
        assemble("# nothing here\n", 0x80006000)


def test_bad_instruction_raises():
    with pytest.raises(AsmError):
        assemble("frobnicate r3, r4", 0x80006000)


def test_every_mnemonic_the_stubs_need_round_trips_through_capstone():
    cs = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)
    src = {
        "cmpwi r0, 30": "cmpwi", "cmplwi r3, 30": "cmplwi", "cmpw r0, r12": "cmpw", "cmplw r0, r12": "cmplw",
        "lwz r4, 8(r1)": "lwz", "stw r3, 8(r1)": "stw", "stwu r1, -32(r1)": "stwu", "lhz r0, 28(r3)": "lhz",
        "lha r0, 28(r3)": "lha", "lbz r0, 0(r3)": "lbz", "stb r0, 0(r3)": "stb", "sth r0, 2(r3)": "sth",
        "mflr r0": "mflr", "mtlr r0": "mtlr", "mtctr r12": "mtctr", "bctrl": "bctrl", "blr": "blr",
        "mulli r3, r3, 0x1c": "mulli", "subfic r3, r3, 30": "subfic", "add r3, r4, r5": "add",
        "ori r12, r12, 0x626c": "ori", "andi. r3, r3, 0xff": "andi.", "extsh r3, r3": "extsh",
        "mr r3, r4": "mr", "neg r3, r3": "neg", "nop": "nop", "dcbf 0, r3": "dcbf", "icbi 0, r3": "icbi",
    }
    for line, mnemonic in src.items():
        code = assemble(line, 0x80006000)
        assert len(code) == 4, line
        assert next(cs.disasm(code, 0x80006000)).mnemonic == mnemonic, line


def _b(pos, target, base=0x80006C00, op=0x48000000):
    return (op | ((target - (base + pos)) & 0x03FFFFFC)).to_bytes(4, "big")


def test_absolute_branches_are_exact_after_data_directives():
    # Keystone 0.9.2 ignores the bytes of .long and .space when it resolves absolute branch targets
    src = "nop\n.long 0x9421ffe0\nb 0x801b7f50\n.space 8\nbl 0x80006100"
    out = assemble(src, 0x80006C00)
    assert out[8:12] == _b(8, 0x801B7F50)
    assert out[20:24] == _b(20, 0x80006100, op=0x48000001)


def test_conditional_absolute_branches_and_cr_fields():
    src = "nop\n.long 0x1\nbeq 0x80006C00\nbne 1, 0x80006C00\nbdnz 0x80006C00\nblt 0x80007000"
    out = assemble(src, 0x80006C00)
    assert out[8:12].hex() == "4182fff8"  # beq back to the start from +8
    assert out[12:16].hex() == "4086fff4"  # bne cr1
    assert out[16:20].hex() == "4200fff0"  # bdnz
    assert out[20:24] == (0x41800000 | ((0x80007000 - (0x80006C00 + 20)) & 0xFFFC)).to_bytes(4, "big")


def test_label_branches_and_register_branches_are_untouched():
    out = assemble("top:\nnop\nb top\nblr\nbctrl\nbeqlr\nbnelr", 0x80006C00)
    assert out.hex() == "60000000" "4bfffffc" "4e800020" "4e800421" "4d820020" "4c820020"
