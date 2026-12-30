# H1: entry of send_use_item(player r3, item id r4) at 0x801B7F4C (replaced word: stwu r1, -0x20(r1)).
# A pack may be used only by the local main player, with the feature active, and only when it is the next tier.
# Otherwise: show the refusal message, return 0 and leave the pack alone (nothing is sent, nothing is consumed).
# Any other item continues into the game's own code, with the replaced stwu re-run first.
#
# Frame (0x20): 0x08 player, 0x0C item id, 0x10 tier, 0x24 saved LR.
    stwu r1, -0x20(r1)
    mflr r0
    stw r0, 0x24(r1)
    stw r3, 0x08(r1)
    stw r4, 0x0C(r1)
    mr r3, r4
    bl {FIND_ITEM_BY_ID}            # r3 = TItem* or 0 (clobbers r0, r3 to r8)
    bl {LIB_PACK_TIER}              # r3 = 0, or the tier 1 to 3
    cmpwi r3, 0
    beq h1_continue
    stw r3, 0x10(r1)
    lwz r3, 0x08(r1)
    bl {LIB_FEATURE_ACTIVE}
    cmpwi r3, 0
    beq h1_refuse
    bl {LIB_PACK_LEVEL}
    addi r3, r3, 1                  # the tier that may be used now
    lwz r0, 0x10(r1)
    cmpw r0, r3
    bne h1_refuse
h1_continue:
    lwz r3, 0x08(r1)
    lwz r4, 0x0C(r1)
    lwz r0, 0x24(r1)
    mtlr r0
    addi r1, r1, 0x20
    b h1_original
h1_refuse:
    li r3, {REFUSE_MSG}
    li r4, 0
    li r5, 0
    li r6, 0
    bl {SHOW_MESSAGE}
    lwz r0, 0x24(r1)
    mtlr r0
    addi r1, r1, 0x20
    li r3, 0
    blr
h1_original:
    {ORIG}
