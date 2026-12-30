# P2: persistence on load, at 0x80200328 in 0x802002E8 (replaced word: lwz r3, -0x46A8(r13)).
# At start the game reads the whole card file asynchronously into the buffer at [r13 - 0x466C] (11 blocks of 0x2000);
# 0x802002E8 then copies the character data (+0x2048, 0x1156C bytes) from it into the character file object. Right after
# that copy the overflow table (4 records of 0x1C0) is read from the padding at OVERFLOW_FILE_OFFSET, but only when the
# file is at least 10 blocks long (the real one has 11), so a short or foreign file is never read past its end. A file
# without our records has zeros there: no magic, nothing to import. The game saves the file again right after loading,
# so the table has to be back before that, and it is. r3 to r12 are dead here; r30 and r31 are not touched.
# (The earlier guess, the loaders 0x801FCE6C and 0x801FD21C, is not what runs at start: the counters showed 0 runs.)
    stwu r1, -0x20(r1)
    mflr r0
    stw r0, 0x24(r1)
    lis r11, {PERSIST_STATS@ha}
    lwz r12, {PERSIST_STATS@l}(r11)
    addi r12, r12, 1
    stw r12, {PERSIST_STATS@l}(r11)
    lwz r0, -0x467C(r13)
    cmpwi r0, 10
    blt p_load_done
    lwz r4, -0x466C(r13)
    cmpwi r4, 0
    beq p_load_done
    lis r3, {OVERFLOW_TABLE@ha}
    addi r3, r3, {OVERFLOW_TABLE@l}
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
