# H4c: where export_inventory loads its total into r3 at 0x801D48E8 (replaced word: lwz r3, -0x480c(r13)).
# r0 holds the caller's return address here (the next instruction is mtlr r0), so r0 must survive; no calls here.
# For the local feature-active export: write the overflow record header (magic, the character's creation timestamp,
# count = total - 30, or 0), then clear EXPORT_ACTIVE. Every export returns at most 30.
    lwz r3, -0x480c(r13)            # the replaced instruction: the total
    lis r11, {EXPORT_ACTIVE@ha}
    lwz r12, {EXPORT_ACTIVE@l}(r11)
    cmpwi r12, 0
    beq h4c_cap
    li r12, 0
    stw r12, {EXPORT_ACTIVE@l}(r11)
    lis r11, {EXPORT_RECORD@ha}
    lwz r12, {EXPORT_RECORD@l}(r11) # the record (0: nothing to write)
    cmpwi r12, 0
    beq h4c_cap
    lis r4, {OVERFLOW_MAGIC@ha}
    addi r4, r4, {OVERFLOW_MAGIC@l}
    stw r4, 0(r12)
    lis r4, {PART2_PTR@ha}
    lwz r4, {PART2_PTR@l}(r4)
    li r5, 0
    cmpwi r4, 0
    beq h4c_stamp
    lwz r5, {PART2_CREATION_TIMESTAMP}(r4)
h4c_stamp:
    stw r5, 4(r12)
    subi r4, r3, 30
    cmpwi r4, 0
    bge h4c_count
    li r4, 0
h4c_count:
    stb r4, 8(r12)
h4c_cap:
    cmpwi r3, 30
    ble h4c_done
    li r3, 30
h4c_done:
