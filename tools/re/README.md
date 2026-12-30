# Research scripts

Quick scripts written while researching the item pack feature (2026-10-25). They are research quality: no tests, minimal error handling. The real toolkit lives in `ragol/` (see the plan). Run them with the project venv's Python, with `-I`.

`dol.py` and `callgraph.py` hardcode nothing but expect a GC DOL. `sdaref.py`, `ctors.py` and `pmt_tools.py` assume the US Plus (3OE2) build: r13 = 0x805DA600, r2 = 0x805DFD00.

| Script | Usage | What it does |
|---|---|---|
| `gcm_inspect.py` | `gcm_inspect.py ISO [REGEX]` | Disc header, FST summary; with REGEX, lists matching files with sizes |
| `gcm_extract.py` | `gcm_extract.py ISO OUTDIR NAME...` | Extracts named files from the ISO |
| `dol.py` | `dol.py DOL info` / `dis ADDR [N]` / `strings REGEX` / `xref ADDR` / `const HEX` / `callers ADDR` / `cmpimm IMM` | DOL sections, Capstone disassembly, string search, lis/addi references, raw constants, bl callers, compare-immediate scan |
| `sdaref.py` | `sdaref.py DOL ADDR...` | Instructions that access ADDR through r13 or r2 |
| `ctors.py` | `ctors.py DOL BASE_CTOR [SLOT...]` | Constructors that call BASE_CTOR, with vtable, type name and chosen vtable slots |
| `callgraph.py` | `callgraph.py DOL IMM DEPTH ROOT...` | Functions reachable from ROOTs (via bl) that contain `cmp* rX, IMM` |
| `ar_map.py` | `ar_map.py GPOE8P.ini` | Memory written and hooks placed by enabled Action Replay codes in a Dolphin game INI |
| `pmt_tools.py` | `pmt_tools.py ItemPMT.prs` | PRS-decompresses ItemPMT and dumps the tool table (it reads past the 25 real classes into other tables; ignore classes above 0x18) |

Needs: `capstone` (dol.py, callgraph.py only uses struct).

## Action Replay codes (2026-12-06)

Written for `docs/research/action-replay-codes.md`. They import each other and the `ragol` package, and need `capstone` (and `unicorn` for `ar_verify.py`). The INI is a Dolphin `GameSettings/GPOE8P.ini` (`data/GPOE8P.ini` is one); the DOLs are read from a release image with `ragol.iso.GcIso(...).read('PsoV3.dol')`. The DOLs never go into the repository.

| Script | Usage | What it does |
|---|---|---|
| `ar_sim.py` | `ar_sim.py INI DOL [--all]` | Simulates Dolphin's Action Replay engine (the rules of Dolphin's `ActionReplay.cpp`) line by line: which lines of each enabled code write and which are skipped |
| `ar_dis.py` | `ar_dis.py DOL INI\|- ADDR[:N]...` | Capstone disassembly; with an INI, every code write applied as its author meant it |
| `ar_candidate.py` | `ar_candidate.py IN.DOL INI OUT.DOL` | Builds a candidate `PsoV3.dol` with the kept codes built in as Dolphin runs them today (code blocks moved to 0x803C7000); the seven words for the parts that never ran are in the report, not here |
| `ar_verify.py` | `ar_verify.py BASE.DOL INI CANDIDATE.DOL` | The 48 static and Unicorn checks: the candidate with no codes against the base with the codes applied |
| `ar_dumpcheck.py` | `ar_dumpcheck.py INI RELEASE.DOL CANDIDATE.DOL CODES_ON.raw [CANDIDATE.raw]` | Compares Dolphin memory dumps (Dump MRAM) with the simulation and the candidate |
