# H4b: inside the export tree walk at 0x801D5258 (replaced word: lwz r4, -0x4800(r13)); r3 = the item, r31 = the node.
# While fewer than 30 entries are written everything is the game's. From the 31st on:
#   - the local feature-active export (EXPORT_ACTIVE) writes entries 31 to 45 into the overflow record of the selected
#     character (the game's own entry writer, destination inside the record) and counts them in the game's counter;
#     the game's destination pointer does not move, so nothing is written past its 30 slot struct;
#   - every other export (another player's inventory, online) drops the extra items.
# Then the walk continues at the game's recursion step (0x801D5280). LR is dead here: the walker saved it in its frame.
    lwz r11, -0x480c(r13)           # entries counted so far
    cmpwi r11, 30
    blt h4b_normal
    cmpwi r11, 45
    bge h4b_skip
    lis r12, {EXPORT_ACTIVE@ha}
    lwz r0, {EXPORT_ACTIVE@l}(r12)
    cmpwi r0, 0
    beq h4b_skip
    lis r12, {EXPORT_RECORD@ha}
    lwz r12, {EXPORT_RECORD@l}(r12)
    cmpwi r12, 0
    beq h4b_skip
    subi r4, r11, 30                # destination: record + OVERFLOW_ITEMS + (count - 30) * ITEM_SIZE
    mulli r4, r4, {ITEM_SIZE}
    add r4, r4, r12
    addi r4, r4, {OVERFLOW_ITEMS}
    bl {EXPORT_ENTRY_WRITE}         # (item r3, destination r4) -> nonzero when it wrote an entry
    cmpwi r3, 0
    beq h4b_skip
    lwz r3, -0x480c(r13)
    addi r3, r3, 1
    stw r3, -0x480c(r13)
h4b_skip:
    b {EXPORT_ENTRY_SKIP}
h4b_normal:
    {ORIG}
