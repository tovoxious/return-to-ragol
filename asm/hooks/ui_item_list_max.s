# The Item List window shows `count/30`: at 0x8027AE1C (replaced word: li r6, 0x1e) it hands the maximum to the counter
# drawing routine 0x80267714(this r3, window r4, count r5, maximum r6). r6 becomes the local player's pack capacity.
# r3, r4 and r5 are the routine's arguments and come back untouched; r0, r11 and r12 are free here.
    stwu r1, -0x20(r1)
    mflr r12
    stw r12, 0x24(r1)
    stw r3, 0x08(r1)
    stw r4, 0x0C(r1)
    stw r5, 0x10(r1)
    bl {LIB_LOCAL_CAPACITY}
    mr r6, r3
    lwz r3, 0x08(r1)
    lwz r4, 0x0C(r1)
    lwz r5, 0x10(r1)
    lwz r0, 0x24(r1)
    mtlr r0
    addi r1, r1, 0x20
