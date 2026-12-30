# H2: entry of TItemObject::use(this r3) at 0x8011626C (replaced word: stwu r1, -0x10(r1)).
# For a pack the original use() never runs. If the owner is the local main player, the feature is active and this is
# the next tier, the pack's flag is set and the item is used up the way the game does it (use sound, effect sound,
# delete by id). Any other pack (a remote player's, out of order, online) is ignored and stays in the inventory.
# Every other item, and a pack whose use guard is already set, continues into the game's own code.
#
# Frame (0x20): 0x08 this, 0x0C tier, 0x24 saved LR.
    stwu r1, -0x20(r1)
    mflr r0
    stw r0, 0x24(r1)
    stw r3, 0x08(r1)
    bl {LIB_PACK_TIER}
    cmpwi r3, 0
    beq h2_continue
    stw r3, 0x0C(r1)
    lwz r3, 0x08(r1)
    bl {TITEM_USE_GUARD}            # the original bails out when this is already set: let it
    cmpwi r3, 0
    bne h2_continue
    lwz r3, 0x08(r1)
    lwz r3, {TITEM_OWNER}(r3)
    cmpwi r3, 0
    beq h2_done
    bl {LIB_FEATURE_ACTIVE}
    cmpwi r3, 0
    beq h2_done
    bl {LIB_PACK_LEVEL}
    addi r3, r3, 1
    lwz r0, 0x0C(r1)
    cmpw r0, r3
    bne h2_done
    lwz r3, 0x0C(r1)
    bl {LIB_PACK_SET_FLAG}
    lwz r3, 0x08(r1)
    li r4, 0x1AF
    bl {TITEM_PLAY_SFX}
    lwz r3, 0x08(r1)
    lis r4, 5
    ori r4, r4, 0xB211              # 0x5B211
    bl {TITEM_PLAY_EFFECT}
    lwz r3, 0x08(r1)
    bl {TITEM_DELETE_A}             # r3 = the item id
    bl {TITEM_DELETE_B}             # delete by id
h2_done:
    lwz r0, 0x24(r1)
    mtlr r0
    addi r1, r1, 0x20
    blr
h2_continue:
    lwz r3, 0x08(r1)
    lwz r0, 0x24(r1)
    mtlr r0
    addi r1, r1, 0x20
    {ORIG}
