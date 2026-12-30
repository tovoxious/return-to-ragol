# Every compare against 30 in the game code (Task 14, step 1)

Generated from `tools/re/capsites.py` on the unmodified `PsoV3.dol` (136 compares or `subfic ..., 30`), then classified by evidence.
Method: of the 56 functions that load an inventory pointer (`player + 0xD00`), only 8006EC20, 801B90C0 and 801B91F0 compare anything with 30; the fourth capacity site, 801D4368, receives its inventory from a caller. No function that loads an inventory pointer compares with 29, 31 or any other number in 25 to 50.

| Category | Sites |
|---|---|
| capacity | 4 |
| struct | 6 |
| area id | 22 |
| other | 104 |

## capacity (hooked, Task 14)

| Compare | Function | Inventory register | Evidence |
|---|---|---|---|
| 8006ED00 cmpwi r0, 30 | 8006EC20 | r3 | inv+0x1C; hooked as cap_8006ED00; r11 and r12 are never read before being written after the compare (read to the end of the function; 801B9248 loads r12 before using it) |
| 801B9188 cmpwi r0, 30 | 801B90C0 | r3 | inv+0x1C; hooked as cap_801B9188; r11 and r12 are never read before being written after the compare (read to the end of the function; 801B9248 loads r12 before using it) |
| 801B9248 cmpwi r0, 30 | 801B91F0 | r3 | inv+0x1C; hooked as cap_801B9248; r11 and r12 are never read before being written after the compare (read to the end of the function; 801B9248 loads r12 before using it) |
| 801D43A8 cmpwi r0, 30 | 801D4368 | r31 | inv+0x1C; hooked as cap_801D43A8; r11 and r12 are never read before being written after the compare (read to the end of the function; 801B9248 loads r12 before using it) |

## struct (must stay 30: they index the 30 slot save struct or the export buffer)

| Compare | Function | Evidence |
|---|---|---|
| 801FC510 cmplwi | 801FC4F4 | character save module: indexes the 30 slot save struct (spec 3.4) |
| 801FDF58 cmpwi | 801FDEE4 | character save module: indexes the 30 slot save struct (spec 3.4) |
| 801FF9E8 cmpwi | 801FF5E4 | character save module: indexes the 30 slot save struct (spec 3.4) |
| 80200B68 cmpwi | 80200B28 | character save module: indexes the 30 slot save struct (spec 3.4) |
| 80200F84 cmpwi | 80200C00 | character save module: indexes the 30 slot save struct (spec 3.4) |
| 802C4070 cmpwi | 802C3F74 | loop over the 30 entries of the 0x1C-stride struct being exported (calls 0x801D4308) |

## area id (22 functions call the same getter)

`0x802034A8` is `lwz r3, -0x463C(r13); blr`: the current area id (floor). These functions compare it with ranges such as 0x17, 0x1E, 0x22, 0x24. Sites: 8006A208, 800D884C, 800D88FC, 800D89A0, 800D8DC0, 800D8EB8, 80153554, 80153604, 80169728, 8017B508, 80188370, 8018A2A4, 8018A408, 80193030, 80197D50, 801AAC7C, 801AB4A0, 801ABF5C, 801ADB0C, 802AFA2C, 802C9C80, 80359324.

## other

- function neither loads player+0xD00 nor calls the inventory routines: 80022290, 80022640, 80022AAC, 80026728, 80030BE4, 8003526C, 80038570, 8003B71C, 80056478, 80056498, 8005D114, 800622B0, 8006232C, 80066A18, 80066B0C, 80066C8C, 80066CF4, 8006DA54, 80071568, 800721B8, 8007479C, 8007BCBC, 8007BCCC, 8007FAAC, 8007FB44, 8009CC2C, 800B39B4, 800B53A4, 800C2EF0, 800C9DB0, 800CE640, 800E6A6C, 800EECD4, 800F3EBC, 80106C68, 801114C0, 8011286C, 8013A484, 8014FF9C, 801505B0, 80150620, 80150888, 801985A4, 801A4660, 801BE8C4, 801C124C, 801C2E54, 801D6F3C, 801D727C, 801DF0B8, 801DFC88, 801DFFFC, 801E0A34, 8022C194, 8022C330, 80231494, 80232CB0, 80232F2C, 80233294, 80237374, 802382C4, 8023912C, 8023A8B8, 8023AADC, 8024172C, 8025F928, 802641AC, 8026A3A0, 8028B558, 802917F0, 802958B0, 802B3264, 802B328C, 802B3BAC, 802BE6F0, 802C3704, 802C4550, 802CF590, 802D20AC, 802D21CC, 802D2588, 802D2634, 802EFBA8, 802F3F54, 802F5AC0, 802F5E64, 802F62D0, 802FA0DC, 802FCCC0, 803114E8, 80319A64, 80323858, 80324664, 803246FC, 8033CE54, 803492B8, 8036B194, 8036C7E4, 8036D9B0, 803E5D88, 803E5E3C, 8042C424

- loads +0x1C of an object that is not an inventory (function loads no player+0xD00): 8003C6EC, 8030F89C

