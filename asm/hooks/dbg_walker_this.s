# Debug hook (group debug, never in a release build) at 0x8022A9AC, inside the game's object tree walker 0x8022A8DC,
# on `lwz r0, 0x14(r29)` (r29 = the node whose children are walked). The crashes at 36 items read this with r29 equal
# to an item id. If r29 is not in main memory the first such case is logged at DEBUG_BAD and the walk simply ends
# (r0 = 0), so the game keeps running. Free registers here: r0, r11, r12.
# DEBUG_BAD words: count, r27 to r31, LR, r1, up to 5 return addresses up the stack (back chain, saved LR at +4), then
# r30's fields +0xC, +0x10, +0x14, its vtable (+0x18) and the vtable entries +8 and +0xC (the methods the walker calls).
    lis r11, 0x8000
    cmplw r29, r11
    blt dbg_bad
    lis r11, 0x8180
    cmplw r29, r11
    bge dbg_bad
    {ORIG}
    b dbg_done
dbg_bad:
    lis r11, {DEBUG_BAD@ha}
    addi r11, r11, {DEBUG_BAD@l}
    lwz r12, 0(r11)
    addi r0, r12, 1
    stw r0, 0(r11)
    cmpwi r12, 0
    bne dbg_end
    stw r27, 4(r11)
    stw r28, 8(r11)
    stw r29, 12(r11)
    stw r30, 16(r11)
    stw r31, 20(r11)
    mflr r0
    stw r0, 24(r11)
    stw r1, 28(r11)
    lis r12, 0x8000                 # r30 = the child whose method just returned with the damaged r29: who is it?
    cmplw r30, r12
    blt dbg_chain
    lis r12, 0x8180
    cmplw r30, r12
    bge dbg_chain
    lwz r0, 0x0C(r30)
    stw r0, 56(r11)
    lwz r0, 0x10(r30)
    stw r0, 60(r11)
    lwz r0, 0x14(r30)
    stw r0, 64(r11)
    lwz r12, 0x18(r30)              # its vtable
    stw r12, 68(r11)
    lis r0, 0x8000
    cmplw r12, r0
    blt dbg_chain
    lis r0, 0x8180
    cmplw r12, r0
    bge dbg_chain
    lwz r0, 0x08(r12)
    stw r0, 72(r11)
    lwz r0, 0x0C(r12)
    stw r0, 76(r11)
dbg_chain:
    lwz r12, 0(r1)
    cmplwi r12, 0
    beq dbg_end
    lwz r0, 4(r12)
    stw r0, 32(r11)
    lwz r12, 0(r12)
    cmplwi r12, 0
    beq dbg_end
    lwz r0, 4(r12)
    stw r0, 36(r11)
    lwz r12, 0(r12)
    cmplwi r12, 0
    beq dbg_end
    lwz r0, 4(r12)
    stw r0, 40(r11)
    lwz r12, 0(r12)
    cmplwi r12, 0
    beq dbg_end
    lwz r0, 4(r12)
    stw r0, 44(r11)
    lwz r12, 0(r12)
    cmplwi r12, 0
    beq dbg_end
    lwz r0, 4(r12)
    stw r0, 48(r11)
dbg_end:
    li r0, 0
dbg_done:
