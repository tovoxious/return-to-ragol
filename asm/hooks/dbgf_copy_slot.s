# Debug hook (group dbgflags, never in a release build): the game's load of a slot's part 2 flags into the array at 0x801F494C (r3 = 0 for the live part 2).
# Every caller is logged. The r3 field holds the game's current slot variable [r13 - 0x468C] instead of the argument.
# Ring at DEBUG_RING: u32 counter at +0, then 8 entries of 16 bytes at +0x10: caller LR, r3, byte 0x7E of the Normal
# quest flag array (where the pack flags live) before the call runs, hook id 14. Runs at the function entry, where
# r0, r11, r12 are free and LR is still the caller's.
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
    lwz r0, -0x468C(r13)
    stw r0, 0x14(r12)
    lis r11, {PACK_FLAG_BYTE@ha}
    lbz r0, {PACK_FLAG_BYTE@l}(r11)
    stw r0, 0x18(r12)
    li r0, 14
    stw r0, 0x1C(r12)
dbgf_copy_slot_skip:
    {ORIG}
