"""Call-graph reachability: which functions containing `cmp* rX, IMM` are reachable from ROOTS within DEPTH.
Usage: callgraph.py DOL IMM DEPTH ROOT [ROOT...]"""
import struct, sys
from collections import deque

path, imm, depth = sys.argv[1], int(sys.argv[2], 0), int(sys.argv[3])
roots = [int(x, 16) for x in sys.argv[4:]]
d = open(path, 'rb').read()
offs = struct.unpack('>18I', d[0:72]); addrs = struct.unpack('>18I', d[72:144]); sizes = struct.unpack('>18I', d[144:216])

funcs = []          # sorted function starts
calls = {}          # func -> set(callees)
hits = {}           # func -> [addr of cmp imm]
for i in range(7):
    o, a, s = offs[i], addrs[i], sizes[i]
    if not s:
        continue
    w = struct.unpack(f'>{s // 4}I', d[o:o + s])
    cur = None
    for k, v in enumerate(w):
        ad = a + k * 4
        if (v & 0xFFFF8000) == 0x94218000:
            cur = ad
            funcs.append(cur)
            calls.setdefault(cur, set())
        if cur is None:
            continue
        op = v >> 26
        if op == 18 and (v & 1):
            li = v & 0x03FFFFFC
            if li & 0x02000000:
                li -= 0x04000000
            calls[cur].add((ad + li) & 0xFFFFFFFF)
        if op in (10, 11) and (v & 0xFFFF) == imm:
            hits.setdefault(cur, []).append(ad)

seen = {r: (0, None) for r in roots}
q = deque(roots)
while q:
    f = q.popleft()
    dep = seen[f][0]
    if dep >= depth:
        continue
    for c in calls.get(f, ()):
        if c not in seen:
            seen[c] = (dep + 1, f)
            q.append(c)

def chain(f):
    out = []
    while f is not None:
        out.append(f"{f:08X}")
        f = seen[f][1]
    return ' <- '.join(out)

for f, (dep, _) in sorted(seen.items(), key=lambda x: x[1][0]):
    if f in hits:
        print(f"depth {dep}: {chain(f)}  cmp@{','.join(f'{h:08X}' for h in hits[f])}")
