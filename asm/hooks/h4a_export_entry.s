# H4a: entry of export_inventory(inv r3, dst r4) at 0x801D48C4 (replaced word: stwu r1, -0x10(r1)).
# Decides once per export whether the inventory being written is the local player's own, feature-active one:
# EXPORT_ACTIVE = 1 and EXPORT_RECORD = the overflow record of the selected character, else both are 0.
# Also only when this session's import of the local player used that same record (SESSION_RECORD, set by h5): otherwise
# the inventory never received the record's items, and writing it from at most 30 items would empty it.
# r3 and r4 (the game's arguments) and LR come back untouched; the library only uses r0, r11, r12 and cr0, all free here.
#
# Frame (0x20): 0x08 inv, 0x0C dst, 0x24 saved LR.
    stwu r1, -0x20(r1)
    mflr r12
    stw r12, 0x24(r1)
    stw r3, 0x08(r1)
    stw r4, 0x0C(r1)
    bl {LIB_INVENTORY_ACTIVE}
    cmpwi r3, 0
    beq h4a_off
    bl {LIB_OVERFLOW_RECORD}
    cmpwi r3, 0
    beq h4a_off
    lis r11, {SESSION_RECORD@ha}
    lwz r12, {SESSION_RECORD@l}(r11)
    cmplw r12, r3
    bne h4a_off
    li r12, 1
    b h4a_store
h4a_off:
    li r3, 0
    li r12, 0
h4a_store:
    lis r11, {EXPORT_ACTIVE@ha}
    stw r12, {EXPORT_ACTIVE@l}(r11)
    lis r11, {EXPORT_RECORD@ha}
    stw r3, {EXPORT_RECORD@l}(r11)
    lwz r3, 0x08(r1)
    lwz r4, 0x0C(r1)
    lwz r0, 0x24(r1)
    mtlr r0
    addi r1, r1, 0x20
    {ORIG}
