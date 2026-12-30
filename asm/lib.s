# Library routines (plan Task 12). Assembled at SECTION_BASE, so the jump table below sits at JUMP_TABLE and the
# routines start at LIB_BASE (the table is exactly 16 words).
#
# Contract: every routine changes only r0, r3, r11, r12 and cr0; LR comes back as it was. Argument and result are r3.
# Never use r0 as the source register of addi/subi/lwz/stw and friends: in those it means the literal 0.
# pack_capacity keeps LR in r0 around its one call, so pack_level must never touch r0 (it does not).

# --- jump table: slot i at JUMP_TABLE + 4 * i ---
b pack_tier                 # 0
b pack_level                # 1
b pack_set_flag             # 2
b is_local_main_player      # 3
b feature_active            # 4
b pack_capacity             # 5
b current_slot              # 6
b overflow_record           # 7
b inventory_active          # 8
b local_capacity            # 9
blr                         # 10 to 15: spare
blr
blr
blr
blr
blr

# r3 = TItem* (may be 0) -> 1, 2 or 3 for item code 03 HOST_CLASS FIRST_SUBTYPE+tier-1, else 0
pack_tier:
    cmpwi r3, 0
    beq pt_zero
    lbz r0, {TITEM_DATA1}(r3)
    cmpwi r0, 3
    bne pt_zero
    lbz r0, {TITEM_CLASS}(r3)
    cmpwi r0, {HOST_CLASS}
    bne pt_zero
    lbz r12, {TITEM_SUBTYPE}(r3)
    subi r12, r12, {FIRST_SUBTYPE}   # not r0: as the source of addi/subi, r0 means the number 0
    cmplwi r12, 3               # unsigned: a subtype below the first wraps to a big number
    bge pt_zero
    addi r3, r12, 1
    blr
pt_zero:
    li r3, 0
    blr

# -> 0 to 3: Mono, Di, Tri flags of the Normal difficulty in the game's global quest flag array, in order, stopping at
# the first clear one. (The array, not part 2: the game copies the array over part 2 when it saves.)
pack_level:
    lis r11, {QUEST_FLAGS@ha}
    addi r11, r11, {QUEST_FLAGS@l}
    li r3, 0
    lbz r12, {PACK_MONO_OFF}(r11)
    andi. r12, r12, {PACK_MONO_MASK}
    beq pl_done
    li r3, 1
    lbz r12, {PACK_DI_OFF}(r11)
    andi. r12, r12, {PACK_DI_MASK}
    beq pl_done
    li r3, 2
    lbz r12, {PACK_TRI_OFF}(r11)
    andi. r12, r12, {PACK_TRI_MASK}
    beq pl_done
    li r3, 3
pl_done:
    blr

# r3 = tier 1 to 3: set that tier's flag in the global quest flag array (anything else: nothing)
pack_set_flag:
    lis r11, {QUEST_FLAGS@ha}
    addi r11, r11, {QUEST_FLAGS@l}
    cmpwi r3, 1
    beq psf_mono
    cmpwi r3, 2
    beq psf_di
    cmpwi r3, 3
    bne psf_done
    lbz r12, {PACK_TRI_OFF}(r11)
    ori r12, r12, {PACK_TRI_MASK}
    stb r12, {PACK_TRI_OFF}(r11)
    blr
psf_di:
    lbz r12, {PACK_DI_OFF}(r11)
    ori r12, r12, {PACK_DI_MASK}
    stb r12, {PACK_DI_OFF}(r11)
    blr
psf_mono:
    lbz r12, {PACK_MONO_OFF}(r11)
    ori r12, r12, {PACK_MONO_MASK}
    stb r12, {PACK_MONO_OFF}(r11)
psf_done:
    blr

# r3 = TObjPlayer* -> 1 when r3 is not 0 and equals players[local client id]
is_local_main_player:
    cmpwi r3, 0
    beq ilm_zero
    lis r11, {LOCAL_CLIENT_ID@ha}
    lwz r11, {LOCAL_CLIENT_ID@l}(r11)
    cmplwi r11, 12
    bge ilm_zero
    slwi r11, r11, 2
    lis r12, {PLAYERS@ha}
    addi r12, r12, {PLAYERS@l}
    lwzx r11, r12, r11
    cmplw r11, r3
    bne ilm_zero
    li r3, 1
    blr
ilm_zero:
    li r3, 0
    blr

# r3 = TObjPlayer* -> 1 in single player (no split screen, no server connection) when r3 is the local main player and
# the selected record is 0 to 3. IS_ONLINE is really the split screen player count (1 online too); CONNECTION is the
# server connection object, set only online.
feature_active:
    cmpwi r3, 0
    beq fa_zero
    lis r11, {IS_ONLINE@ha}
    lwz r11, {IS_ONLINE@l}(r11)
    cmpwi r11, {OFFLINE_VALUE}
    bne fa_zero
    lis r11, {CONNECTION@ha}
    lwz r11, {CONNECTION@l}(r11)
    cmpwi r11, 0
    bne fa_zero
    lis r11, {CHAR_SLOT@ha}
    lwz r11, {CHAR_SLOT@l}(r11)
    cmplwi r11, 3
    bgt fa_zero
    lis r11, {LOCAL_CLIENT_ID@ha}
    lwz r11, {LOCAL_CLIENT_ID@l}(r11)
    cmplwi r11, 12
    bge fa_zero
    slwi r11, r11, 2
    lis r12, {PLAYERS@ha}
    addi r12, r12, {PLAYERS@l}
    lwzx r11, r12, r11
    cmplw r11, r3
    bne fa_zero
    li r3, 1
    blr
fa_zero:
    li r3, 0
    blr

# r3 = inventory object -> 1 when it is the local player's own inventory in single player (as feature_active: no split
# screen, no server connection) and the selected record is 0 to 3, else 0. Never touches r0.
inventory_active:
    lis r11, {LOCAL_CLIENT_ID@ha}
    lwz r11, {LOCAL_CLIENT_ID@l}(r11)
    cmplwi r11, 12
    bge ia_zero
    slwi r11, r11, 2
    lis r12, {PLAYERS@ha}
    addi r12, r12, {PLAYERS@l}
    lwzx r12, r12, r11          # r12 = players[local]
    cmpwi r12, 0
    beq ia_zero
    lwz r11, {PLAYER_INVENTORY}(r12)
    cmplw r11, r3
    bne ia_zero
    lis r11, {IS_ONLINE@ha}
    lwz r11, {IS_ONLINE@l}(r11)
    cmpwi r11, {OFFLINE_VALUE}
    bne ia_zero
    lis r11, {CONNECTION@ha}
    lwz r11, {CONNECTION@l}(r11)
    cmpwi r11, 0
    bne ia_zero
    lis r11, {CHAR_SLOT@ha}
    lwz r11, {CHAR_SLOT@l}(r11)
    cmplwi r11, 3
    bgt ia_zero
    li r3, 1
    blr
ia_zero:
    li r3, 0
    blr

# r3 = inventory object -> 30 + 5 * pack_level when it is the local player's own inventory and the feature is active, else 30
pack_capacity:
    mflr r0
    bl inventory_active
    cmpwi r3, 0
    beq pcap_30
    bl pack_level
    mtlr r0
    mulli r3, r3, 5
    addi r3, r3, 30
    blr
pcap_30:
    mtlr r0
    li r3, 30
    blr

# -> the selected record 0 to 3, or -1 (temporary records 4 to 6 and anything else)
current_slot:
    lis r11, {CHAR_SLOT@ha}
    lwz r3, {CHAR_SLOT@l}(r11)
    cmplwi r3, 3
    ble cs_done
    li r3, -1
cs_done:
    blr

# -> OVERFLOW_TABLE + slot * OVERFLOW_RECORD_SIZE, or 0 when there is no main slot
overflow_record:
    lis r11, {CHAR_SLOT@ha}
    lwz r3, {CHAR_SLOT@l}(r11)
    cmplwi r3, 3
    bgt or_zero
    mulli r3, r3, {OVERFLOW_RECORD_SIZE}
    lis r11, {OVERFLOW_TABLE@ha}
    addi r11, r11, {OVERFLOW_TABLE@l}
    add r3, r3, r11
    blr
or_zero:
    li r3, 0
    blr

# -> pack_capacity of the local player's own inventory (30 when there is no local player or no inventory yet)
local_capacity:
    lis r11, {LOCAL_CLIENT_ID@ha}
    lwz r11, {LOCAL_CLIENT_ID@l}(r11)
    cmplwi r11, 12
    bge lc_30
    slwi r11, r11, 2
    lis r12, {PLAYERS@ha}
    addi r12, r12, {PLAYERS@l}
    lwzx r12, r12, r11
    cmpwi r12, 0
    beq lc_30
    lwz r3, {PLAYER_INVENTORY}(r12)
    cmpwi r3, 0
    beq lc_30
    b pack_capacity             # tail call: LR stays the caller's
lc_30:
    li r3, 30
    blr
