# S-Rank names (release 1.3.2c8), in place of 0x8010E678 to 0x8010E717 of the item name function 0x8010E59C.
# r29 item bytes, r30 the row's name, r31 output, r1+0xC the typed name: a marker, then up to 8 letters.
        mr r3, r29
        bl 0x8010ea38           # the item's ItemPMT row, 0 when there is none
        lis r4, {FMT@ha}        # "%s %s +%d", and 12 bytes later "%s %s"
        addi r4, r4, {FMT@l}
        lbz r7, 3(r29)          # grind
        addi r5, r1, 0xd        # the typed letters
        cmplwi r7, 0
        bne grind
        addi r4, r4, 0xc
grind:  cmplwi r3, 0
        beq typed
        lwz r3, 0(r3)           # text id: the plain S-Rank names are 357 to 381 and 455 to 459
        addi r3, r3, -357
        cmplwi r3, 24
        ble typed
        addi r3, r3, -98
        cmplwi r3, 4
        bgt one                 # a named S-Rank: never the typed letters
typed:  lbz r0, 0xc(r1)
        cmplwi r0, 0x42         # marker 'B': the typed letters are the whole name, as before
        bne both
        mr r30, r5
        b one
both:   mr r6, r30
        lbz r0, 0(r5)
        cmplwi r0, 0
        bne print
one:    addi r4, r4, 3          # skip the first "%s " of the format
        mr r5, r30
        mr r6, r7
print:  mr r3, r31
        crclr 6
        bl 0x8039a924           # sprintf
        b 0x8010ea24
