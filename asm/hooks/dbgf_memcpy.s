# Debug hook (group dbgflags, never in a release build): the game's memcpy(dst r3, src r4, size r5) at 0x8000E41C
# Logged only when the destination range [r3, r3 + r5) covers the pack flag byte (PACK_FLAG_BYTE). Ring at DEBUG_RING:
# u32 counter at +0, then 8 entries of 16 bytes at +0x10: caller LR, destination r3, the byte that would be written
# there, hook id 21. Runs at the function entry, where r6 to r12 are free and LR is still the caller's.
    lis r11, {PACK_FLAG_BYTE@ha}
    addi r11, r11, {PACK_FLAG_BYTE@l}
    subf r12, r3, r11               # offset of the byte inside the destination
    cmplw r12, r5                   # unsigned: below the destination wraps to a big number
    bge dbgf_memcpy_skip
    lbzx r0, r4, r12                # the byte copied onto it
    lis r11, {DEBUG_RING@ha}
    addi r11, r11, {DEBUG_RING@l}
    lwz r12, 0(r11)
    addi r6, r12, 1
    stw r6, 0(r11)
    andi. r12, r12, 7
    slwi r12, r12, 4
    add r12, r12, r11
    mflr r6
    stw r6, 0x10(r12)
    stw r3, 0x14(r12)
    stw r0, 0x18(r12)
    li r6, 21
    stw r6, 0x1C(r12)
dbgf_memcpy_skip:
    {ORIG}
