# Debug hook (group debug, never in a release build): logs who calls the inventory listing helper at 0x801D4D20.
# Ring at DEBUG_RING: u32 counter at +0, then 8 entries of 16 bytes at +0x10: caller LR, r4 (the buffer), r1, hook id.
# Runs at the function entry, where r0, r11, r12 are free and LR is still the caller's.
    lis r11, {DEBUG_RING@ha}
    addi r11, r11, {DEBUG_RING@l}
    lwz r12, 0(r11)
    addi r0, r12, 1
    stw r0, 0(r11)
    andi. r12, r12, 7
    slwi r12, r12, 4
    add r12, r12, r11
    mflr r0
    stw r0, 0x10(r12)
    stw r4, 0x14(r12)
    stw r1, 0x18(r12)
    li r0, 3
    stw r0, 0x1C(r12)
    {ORIG}
