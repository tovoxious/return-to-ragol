"""tovox does not want em dashes or en dashes in anything written for them (plan Global Constraints)."""
from ragol.config import ROOT

DASHES = (chr(0x2014), chr(0x2013))
SUFFIXES = {".py", ".md", ".s", ".toml", ".json", ".txt", ".bat"}
SKIP_DIRS = {".venv", "build", "__pycache__", ".pytest_cache", "newserv", "backups"}


def test_no_em_or_en_dashes():
    bad = []
    for p in ROOT.rglob("*"):
        if not p.is_file() or p.suffix not in SUFFIXES or SKIP_DIRS & set(p.relative_to(ROOT).parts):
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for n, line in enumerate(text.splitlines(), 1):
            if any(d in line for d in DASHES):
                bad.append(f"{p.relative_to(ROOT)}:{n}")
    assert not bad, bad
