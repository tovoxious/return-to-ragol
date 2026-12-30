# P1: persistence on save, at 0x80200AF0 in the character save routine 0x80200A44 (replaced word: addi r3, r1, 8).
# 0x801E17F4 has just built the card file image (header, then the character data at +0x2048, 11 blocks = 0x16000 bytes)
# in the buffer at [r13 - 0x466C]. The overflow table (4 records of 0x1C0) goes into the free padding of that image at
# OVERFLOW_FILE_OFFSET, behind the data that ends at 0x135B4. r3 to r12 are dead here; r30 and r31 are not touched.
# r30 is the routine's argument, which picks the file object it saves (0x80200AC0): nonzero the main one (memory card A,
# OVERFLOW_TABLE), 0 the second one (the split screen import from memory card B, OVERFLOW_TABLE_B; only 0x80200504
# passes 0). Each card gets its own table back.
    stwu r1, -0x20(r1)
    mflr r0
    stw r0, 0x24(r1)
    lis r11, {PERSIST_STATS@ha}
    lwz r12, {PERSIST_STATS@l}(r11)
    addis r12, r12, 1
    stw r12, {PERSIST_STATS@l}(r11)
    lwz r3, -0x466C(r13)
    cmpwi r3, 0
    beq p_save_done
    addis r3, r3, {OVERFLOW_FILE_OFFSET@ha}
    addi r3, r3, {OVERFLOW_FILE_OFFSET@l}
    lis r4, {OVERFLOW_TABLE@ha}
    addi r4, r4, {OVERFLOW_TABLE@l}
    cmpwi r30, 0
    bne p_save_copy
    lis r4, {OVERFLOW_TABLE_B@ha}
    addi r4, r4, {OVERFLOW_TABLE_B@l}
p_save_copy:
    li r5, {OVERFLOW_TABLE_SIZE}
    bl {MEMCPY}
p_save_done:
    lwz r0, 0x24(r1)
    mtlr r0
    addi r1, r1, 0x20
    {ORIG}
