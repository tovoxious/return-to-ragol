# Capacity hook at 0x801B92BC (can_hold_item variant 0x801B91F0, the path for items the game cannot classify, which the
# shop buy list and the bank withdraw list take): replaces `li r4, 30`, the constant of a branchless `count < 30` compare
# (the instructions after it are `lha r0, 0x1c(r3)` and the xor/srawi idiom). r3 = the inventory object on entry and
# stays so; r4 becomes pack_capacity(r3). r0, r11 and r12 are free here (r0 is loaded next, the epilogue reloads r0).
    stwu r1, -0x20(r1)
    mflr r12
    stw r12, 0x24(r1)
    stw r3, 0x08(r1)
    bl {LIB_PACK_CAPACITY}
    mr r4, r3
    lwz r3, 0x08(r1)
    lwz r0, 0x24(r1)
    mtlr r0
    addi r1, r1, 0x20
