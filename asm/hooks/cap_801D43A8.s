# Capacity hook at 0x801D43A8 (the inventory snapshot count check): replaces `cmpwi r0, 30`.
# On entry r0 = the item count and r31 = the inventory object. We compare r0 with pack_capacity(r31) instead of 30,
# so the branch that follows the compare reads our result in cr0. r11 and r12 are free after this compare (checked in
# game-program.md), r0 and r3 are given back untouched, LR and SP are restored before the compare.
    stwu r1, -0x20(r1)
    mflr r12
    stw r12, 0x24(r1)
    stw r0, 0x08(r1)
    stw r3, 0x0C(r1)
    mr r3, r31
    bl {LIB_PACK_CAPACITY}
    mr r12, r3
    lwz r0, 0x08(r1)
    lwz r3, 0x0C(r1)
    lwz r11, 0x24(r1)
    mtlr r11
    addi r1, r1, 0x20
    cmpw r0, r12                    # the branch after the original compare reads this
