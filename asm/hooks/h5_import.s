# H5: inside import_inventory (0x801B81E8, player r3 saved in r28) at 0x801B8240, right after the game's loop has created
# the TItems of the 30 slot list (replaced word: cmpwi r3, 0, which tests the result of the call before it).
# For the local feature-active player: if the character's overflow record is valid (magic, same creation timestamp,
# count 0 to 15), its items are created exactly like the game's own entries: a fresh item id from the same allocator,
# then the per entry routine. A record from another character or an older save (timestamp differs) is cleared, not used.
# SESSION_RECORD remembers the decision for the exports (h4a): the record when the import was active, 0 when the local
# main player's import was not (split screen, online, a temporary record). An export never writes a record this
# session's import did not fill, so 30 items never empty it (an online session saved after the connection is gone).
# Another player's import leaves it alone. r3 comes back untouched. r29 to r31 are scratch: the function is finished with them and restores the caller's values
# with `lmw r28` at its end. r28 (the player) is never written.
#
# Frame (0x20): 0x08 r3, 0x24 saved LR.
    stwu r1, -0x20(r1)
    mflr r0
    stw r0, 0x24(r1)
    stw r3, 0x08(r1)
    mr r3, r28
    bl {LIB_FEATURE_ACTIVE}
    cmpwi r3, 0
    bne h5_active
    mr r3, r28
    bl {LIB_IS_LOCAL_MAIN_PLAYER}
    cmpwi r3, 0
    beq h5_done                     # another player: not ours to decide
    li r3, 0                        # the local main player, inactive: no record for this session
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
    lwz r3, 0x08(r1)
    lwz r0, 0x24(r1)
    mtlr r0
    addi r1, r1, 0x20
    {ORIG}
