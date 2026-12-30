# P3: persistence on load, the second copy routine 0x80200418, at 0x80200450 (replaced word: lwz r3, -0x46A4(r13)).
# Like p_load_a.s, but 0x80200418 fills the SECOND character file object: the split screen import of a player from
# memory card B. So the table read from the padding of the same file buffer [r13 - 0x466C] is card B's and goes into
# OVERFLOW_TABLE_B, never over card A's OVERFLOW_TABLE (S3: card A was saved with card B's records and lost its own).
    stwu r1, -0x20(r1)
    mflr r0
    stw r0, 0x24(r1)
    lis r11, {PERSIST_STATS@ha}
    lwz r12, {PERSIST_STATS@l}(r11)
    addi r12, r12, 256
    stw r12, {PERSIST_STATS@l}(r11)
    lwz r0, -0x467C(r13)
    cmpwi r0, 10
    blt p_load_done
    lwz r4, -0x466C(r13)
    cmpwi r4, 0
    beq p_load_done
    lis r3, {OVERFLOW_TABLE_B@ha}
    addi r3, r3, {OVERFLOW_TABLE_B@l}
    addis r4, r4, {OVERFLOW_FILE_OFFSET@ha}
    addi r4, r4, {OVERFLOW_FILE_OFFSET@l}
    li r5, {OVERFLOW_TABLE_SIZE}
    bl {MEMCPY}
    lis r11, {PERSIST_STATS@ha}
    lwz r12, {PERSIST_STATS@l}(r11)
    addis r12, r12, 0x100
    stw r12, {PERSIST_STATS@l}(r11)
p_load_done:
    lwz r0, 0x24(r1)
    mtlr r0
    addi r1, r1, 0x20
    {ORIG}
