import struct, sys, os
from collections import Counter

path = sys.argv[1]
size = os.path.getsize(path)
with open(path, 'rb') as f:
    hdr = f.read(0x440)
    game_id = hdr[0:6].decode('ascii', 'replace')
    disc_no, version = hdr[6], hdr[7]
    magic = struct.unpack('>I', hdr[0x1C:0x20])[0]
    name = hdr[0x20:0x400].split(b'\0')[0].decode('shift_jis', 'replace')
    dol_off, fst_off, fst_size = struct.unpack('>III', hdr[0x420:0x42C])
    print(f"size={size:,} bytes")
    print(f"game_id={game_id} disc={disc_no} version={version} magic={magic:#x}")
    print(f"name={name!r}")
    print(f"dol_off={dol_off:#x} fst_off={fst_off:#x} fst_size={fst_size:#x}")

    f.seek(dol_off)
    dol = f.read(0x100)
    text_offs = struct.unpack('>7I', dol[0:28])
    data_offs = struct.unpack('>11I', dol[28:72])
    text_sizes = struct.unpack('>7I', dol[0x90:0x90+28])
    data_sizes = struct.unpack('>11I', dol[0xAC:0xAC+44])
    entry = struct.unpack('>I', dol[0xE0:0xE4])[0]
    dol_len = max(o + s for o, s in zip(text_offs + data_offs, text_sizes + data_sizes))
    print(f"main.dol approx size={dol_len:,} entry={entry:#x}")

    f.seek(fst_off)
    fst = f.read(fst_size)

n = struct.unpack('>I', fst[8:12])[0]
str_tab = fst[n * 12:]

def name_at(o):
    return str_tab[o:str_tab.index(b'\0', o)].decode('shift_jis', 'replace')

files, dirs = [], []
def walk(i, end, prefix):
    while i < end:
        flags_name, a, b = struct.unpack('>III', fst[i * 12:i * 12 + 12])
        is_dir = flags_name >> 24
        nm = name_at(flags_name & 0xFFFFFF)
        if is_dir:
            dirs.append(prefix + nm + '/')
            walk(i + 1, b, prefix + nm + '/')
            i = b
        else:
            files.append((prefix + nm, a, b))
            i += 1

walk(1, n, '')
print(f"files={len(files)} dirs={len(dirs)}")
print("dirs:", dirs[:40])
ext = Counter(os.path.splitext(p)[1].lower() or '(none)' for p, _, _ in files)
print("extensions:", ext.most_common(40))
if len(sys.argv) > 2:
    import re
    pat = re.compile(sys.argv[2], re.I)
    for p, o, s in files:
        if pat.search(p):
            print(f"  match {s:>10,}  {p}")
    sys.exit()
print("largest files:")
for p, o, s in sorted(files, key=lambda x: -x[2])[:20]:
    print(f"  {s:>12,}  {p}")
