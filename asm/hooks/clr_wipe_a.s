# clr_wipe_a: one of the two places the game wipes the selected character's items (function 0x801FF5E4, before the part 2 clear at 0x801FFA00).
# The character's overflow record goes with them: its magic and count are cleared (nothing happens for the temporary
# records 4 to 6). Only r3 and r4 are used besides the library's r0, r11, r12: all are dead here (the replaced
# instruction reloads r3, r4 is loaded again below, r0 is written before it is read). LR is dead too: the next
# instruction after the replaced one is a call, and the function keeps its return address in its frame.
    bl {LIB_OVERFLOW_RECORD}
    cmpwi r3, 0
    beq clr_wipe_a_done
    li r4, 0
    stw r4, 0(r3)
    stb r4, 8(r3)
clr_wipe_a_done:
    {ORIG}
