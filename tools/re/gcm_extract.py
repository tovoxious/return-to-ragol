"""Extract named files from a GameCube ISO. Usage: gcm_extract.py ISO OUTDIR NAME [NAME...]"""
import os, struct, sys

iso, outdir, names = sys.argv[1], sys.argv[2], set(sys.argv[3:])
os.makedirs(outdir, exist_ok=True)
with open(iso, 'rb') as f:
    f.seek(0x424)
    fst_off, fst_size = struct.unpack('>II', f.read(8))
    f.seek(fst_off)
    fst = f.read(fst_size)
    n = struct.unpack('>I', fst[8:12])[0]
    strs = fst[n * 12:]
    for i in range(1, n):
        fn, a, b = struct.unpack('>III', fst[i * 12:i * 12 + 12])
        if fn >> 24:
            continue
        o = fn & 0xFFFFFF
        name = strs[o:strs.index(b'\0', o)].decode('shift_jis')
        if name in names:
            f.seek(a)
            with open(os.path.join(outdir, name), 'wb') as g:
                g.write(f.read(b))
            print('extracted', name, b)
