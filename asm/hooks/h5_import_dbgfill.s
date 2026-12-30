# DEBUG VARIANT (group debugfill, never in a release build): the same as h5_import.s, and afterwards the local active
# inventory is topped up to its pack capacity with Sabers so a test starts with a full pack. Frame 0x50.
# H5: inside import_inventory (0x801B81E8, player r3 saved in r28) at 0x801B8240, right after the game's loop has created
# the TItems of the 30 slot list (replaced word: cmpwi r3, 0, which tests the result of the call before it).
# For the local feature-active player: if the character's overflow record is valid (magic, same creation timestamp,
# count 0 to 15), its items are created exactly like the game's own entries: a fresh item id from the same allocator,
# then the per entry routine. A record from another character or an older save (timestamp differs) is cleared, not used.
# r3 comes back untouched. r29 to r31 are scratch: the function is finished with them and restores the caller's values
# with `lmw r28` at its end. r28 (the player) is never written.
#
# Frame (0x20): 0x08 r3, 0x24 saved LR.
    stwu r1, -0x50(r1)
    mflr r0
    stw r0, 0x54(r1)
    stw r3, 0x08(r1)
    mr r3, r28
    bl {LIB_FEATURE_ACTIVE}
    cmpwi r3, 0
    bne h5_active
    mr r3, r28
    bl {LIB_IS_LOCAL_MAIN_PLAYER}
    cmpwi r3, 0
    beq h5_done                     # another player: not ours to decide
    li r3, 0                        # the local main player, inactive: no record for this session (as h5_import.s)
    b h5_session
h5_active:
    bl {LIB_OVERFLOW_RECORD}
h5_session:
    lis r11, {SESSION_RECORD@ha}
    stw r3, {SESSION_RECORD@l}(r11)
    mr. r29, r3                     # r29 = this character's record
    beq h5_done
    lwz r4, 0(r29)
    lis r5, {OVERFLOW_MAGIC@ha}
    addi r5, r5, {OVERFLOW_MAGIC@l}
    cmpw r4, r5
    bne h5_done                     # never written (a fresh save): nothing to do
    lis r4, {PART2_PTR@ha}
    lwz r4, {PART2_PTR@l}(r4)
    cmpwi r4, 0
    beq h5_clear
    lwz r4, {PART2_CREATION_TIMESTAMP}(r4)
    lwz r5, 4(r29)
    cmpw r4, r5
    bne h5_clear                    # belongs to another character or an earlier save
    lbz r30, 8(r29)
    cmplwi r30, 15
    bgt h5_clear
    cmpwi r30, 0
    beq h5_done
    addi r29, r29, {OVERFLOW_ITEMS}
    li r31, 0
h5_loop:
    mr r3, r28
    bl {IMPORT_CLIENT_ID}
    bl {IMPORT_NEW_ITEM_ID}
    stw r3, {IMPORT_ENTRY_ID}(r29)
    mr r3, r28
    mr r4, r29
    bl {IMPORT_CREATE_ONE}
    addi r29, r29, {ITEM_SIZE}
    addi r31, r31, 1
    cmpw r31, r30
    blt h5_loop
    b h5_done
h5_clear:
    li r4, 0
    stw r4, 0(r29)
    stb r4, 8(r29)
h5_done:
    mr r3, r28
    bl {LIB_FEATURE_ACTIVE}
    cmpwi r3, 0
    beq dbg_end
    lwz r3, {PLAYER_INVENTORY}(r28)
    cmpwi r3, 0
    beq dbg_end
    bl {LIB_PACK_CAPACITY}
    mr r30, r3                      # the capacity
    li r31, 0                       # safety counter
dbg_loop:
    lwz r4, {PLAYER_INVENTORY}(r28)
    lha r0, {INV_COUNT}(r4)
    cmpw r0, r30
    bge dbg_end
    cmpwi r31, 60
    bge dbg_end
    addi r31, r31, 1
    addi r29, r1, 0x20              # an entry of 0x1C bytes on our frame: present, no flags, data1 00 01 00 (a Saber)
    li r0, 0
    stw r0, 0(r29)
    stw r0, 4(r29)
    stw r0, 0x0C(r29)
    stw r0, 0x10(r29)
    stw r0, 0x18(r29)
    li r0, 1
    sth r0, 0(r29)
    lis r0, 1
    stw r0, 8(r29)
    mr r3, r28
    bl {IMPORT_CLIENT_ID}
    bl {IMPORT_NEW_ITEM_ID}
    stw r3, {IMPORT_ENTRY_ID}(r29)
    mr r3, r28
    mr r4, r29
    bl {IMPORT_CREATE_ONE}
    b dbg_loop
dbg_end:
    lwz r3, 0x08(r1)
    lwz r0, 0x54(r1)
    mtlr r0
    addi r1, r1, 0x50
    {ORIG}
