"""PowerPC assembly through Keystone, with {SYMBOL} substitution and register-name preprocessing."""
from __future__ import annotations

import re
from collections.abc import Mapping

from keystone import KS_ARCH_PPC, KS_MODE_BIG_ENDIAN, KS_MODE_PPC32, Ks, KsError


class AsmError(Exception):
    """Keystone rejected the source, or produced nothing."""


_SYMBOL = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?:@(h|lu|ha|l))?\}")
_REGISTER = re.compile(r"\b(?:r([0-9]|[12][0-9]|3[01])|(sp))\b")
_COMMENT = re.compile(r"#.*")


def _substitute(source: str, symbols: Mapping[str, int]) -> str:
    def repl(m: re.Match) -> str:
        name, form = m.group(1), m.group(2)
        value = symbols[name]  # KeyError for an unknown symbol, on purpose
        if form is None:
            return f"0x{value:x}"
        if form == "h":
            return str((value >> 16) & 0xFFFF)
        if form == "lu":
            return str(value & 0xFFFF)
        if form == "ha":
            return str(((value + 0x8000) >> 16) & 0xFFFF)
        low = value & 0xFFFF  # "l": signed low half, for lwz/addi offsets paired with @ha
        return str(low - 0x10000 if low >= 0x8000 else low)

    return _SYMBOL.sub(repl, source)


def _numeric_registers(source: str) -> str:
    return _REGISTER.sub(lambda m: "1" if m.group(2) else m.group(1), source)


# A branch whose last operand is a number: b, bl, beq, bne cr1, ... (not blr, bctr, beqlr: those have no target)
_NUMERIC_BRANCH = re.compile(
    r"^(?P<head>\s*(?:[A-Za-z_]\w*:\s*)*(?P<op>b[a-z]*[+-]?)\s+(?:[^,\s]+\s*,\s*)*)(?P<target>0[xX][0-9a-fA-F]+|\d+)\s*$"
)


def _relative_to_start(text: str, address: int) -> str:
    """Rewrite `b 0x801b7f50` as `b __start+N`.

    Keystone 0.9.2 leaves the bytes of data directives (.long, .space) out of its position count when it
    resolves a numeric branch target, so a branch after one lands 4 bytes off per directive. Labels are
    resolved correctly, so every numeric target is expressed against the `__start` label instead.
    """
    out = []
    for line in text.splitlines():
        m = _NUMERIC_BRANCH.match(line)
        if m and m.group("op").rstrip("+-") not in ("ba", "bla"):  # ba/bla take absolute targets: leave them
            delta = int(m.group("target"), 0) - address
            line = f"{m.group('head')}__start{'+' if delta >= 0 else '-'}{abs(delta)}"
        out.append(line)
    return "\n".join(out)


def assemble(source: str, address: int, symbols: Mapping[str, int] | None = None) -> bytes:
    """Assemble `source` for `address`, which must be the final address (branches resolve against it)."""
    text = "\n".join(_COMMENT.sub("", line) for line in source.splitlines())
    text = _substitute(text, symbols or {})
    text = _numeric_registers(text)
    text = _relative_to_start(text, address)
    # Keystone returns nothing for a source made only of data directives unless a label comes first.
    text = "__start:\n" + text
    try:
        encoding, _count = Ks(KS_ARCH_PPC, KS_MODE_PPC32 | KS_MODE_BIG_ENDIAN).asm(text, address)
    except KsError as e:
        raise AsmError(f"{e}\n--- source ---\n{text}") from e
    if not encoding:
        raise AsmError("Keystone produced no output")
    return bytes(encoding)
