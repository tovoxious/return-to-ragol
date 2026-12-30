"""Summarize memory written by enabled (decrypted) Action Replay codes in a Dolphin GameSettings INI.
Usage: ar_map.py GPOE8P.ini"""
import re, sys
from collections import defaultdict

text = open(sys.argv[1], encoding='utf-8', errors='replace').read()
sections = re.split(r'^\[(.+?)\]\s*$', text, flags=re.M)
sec = {sections[i]: sections[i + 1] for i in range(1, len(sections) - 1, 2)}
enabled = {l.strip()[1:] for l in sec.get('ActionReplay_Enabled', '').splitlines() if l.strip().startswith('$')}

codes, cur = defaultdict(list), None
for line in sec.get('ActionReplay', '').splitlines():
    line = line.strip()
    if line.startswith('$'):
        cur = line[1:]
    elif cur and re.fullmatch(r'[0-9A-Fa-f]{8} [0-9A-Fa-f]{8}', line):
        codes[cur].append(tuple(int(x, 16) for x in line.split()))

for name in sorted(enabled):
    lines = codes.get(name, [])
    writes, hooks = [], []
    i = 0
    while i < len(lines):
        a, v = lines[i]
        typ = (a >> 25) & 0x7F
        addr = (a & 0x01FFFFFF) | 0x80000000
        sub = a >> 24
        if a == 0 and v == 0:
            i += 1
            continue
        if sub in (0x00, 0x01):
            writes.append((addr, 'b'))
        elif sub in (0x02, 0x03):
            writes.append((addr, 'h'))
        elif sub in (0x04, 0x05):
            writes.append((addr, 'w'))
            # branch instruction written into game code?
            if (v >> 26) == 18:
                li = v & 0x03FFFFFC
                if li & 0x02000000:
                    li -= 0x04000000
                hooks.append((addr, (addr + li) & 0xFFFFFFFF))
        else:
            writes.append((addr, f'type{sub:02X}'))
        i += 1
    low = sorted({w for w, _ in writes if w < 0x8000C000})
    rng = f"{low[0]:08X}-{low[-1]:08X}" if low else '-'
    hk = ' '.join(f"{h:08X}->{t:08X}" for h, t in hooks if h >= 0x8000C000)
    other = sorted({w for w, k in writes if w >= 0x8000C000 and not any(w == h for h, _ in hooks)})
    print(f"{name[:52]:52s} lines={len(lines):3d} low={rng} hooks=[{hk}] patches={' '.join(f'{x:08X}' for x in other[:6])}{' ...' if len(other) > 6 else ''}")
