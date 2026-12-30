"""Unicorn (PPC32 big endian) harness used by tests: real game code against synthetic memory."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping

from unicorn import UC_ARCH_PPC, UC_HOOK_CODE, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, Uc, UcError
from unicorn import ppc_const as ppc

from ragol.dol import Dol

MEM_BASE = 0x80000000
MEM_SIZE = 0x01800000
SENTINEL = 0x817FFF00  # LR value at the start of a call: reaching it means the function returned
STACK_TOP = 0x81700000
R2, R13 = 0x805DFD00, 0x805DA600
BLR = bytes.fromhex("4E800020")

_SPECIAL = {"lr": ppc.UC_PPC_REG_LR, "ctr": ppc.UC_PPC_REG_CTR, "cr": ppc.UC_PPC_REG_CR,
            "xer": ppc.UC_PPC_REG_XER, "msr": ppc.UC_PPC_REG_MSR}


class EmuTimeout(Exception):
    """The call ran max_insns instructions without returning or reaching `stop`."""


class Emu:
    def __init__(self) -> None:
        self.uc = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
        self.uc.mem_map(MEM_BASE, MEM_SIZE)  # read, write, execute
        self.uc.hook_add(UC_HOOK_CODE, lambda uc, addr, size, data: uc.emu_stop(), None, SENTINEL, SENTINEL)

    # --- memory ---
    def load(self, address: int, data: bytes) -> None:
        self.uc.mem_write(address, bytes(data))

    def load_dol(self, dol: Dol) -> None:
        for s in dol.sections:
            if MEM_BASE <= s.address and s.address + s.size <= MEM_BASE + MEM_SIZE:
                self.load(s.address, dol.read(s.address, s.size))

    def read(self, address: int, size: int) -> bytes:
        return bytes(self.uc.mem_read(address, size))

    def w8(self, address: int, value: int) -> None:
        self.load(address, (value & 0xFF).to_bytes(1, "big"))

    def w16(self, address: int, value: int) -> None:
        self.load(address, (value & 0xFFFF).to_bytes(2, "big"))

    def w32(self, address: int, value: int) -> None:
        self.load(address, (value & 0xFFFFFFFF).to_bytes(4, "big"))

    def r8(self, address: int) -> int:
        return self.read(address, 1)[0]

    def r16(self, address: int) -> int:
        return int.from_bytes(self.read(address, 2), "big")

    def r32(self, address: int) -> int:
        return int.from_bytes(self.read(address, 4), "big")

    # --- registers ---
    def reg(self, n: int | str) -> int:
        return self.uc.reg_read(_SPECIAL[n] if isinstance(n, str) else ppc.UC_PPC_REG_0 + n)

    def set_reg(self, n: int | str, value: int) -> None:
        self.uc.reg_write(_SPECIAL[n] if isinstance(n, str) else ppc.UC_PPC_REG_0 + n, value & 0xFFFFFFFF)

    @property
    def pc(self) -> int:
        return self.uc.reg_read(ppc.UC_PPC_REG_PC)

    def cr0(self) -> str:
        field = (self.reg("cr") >> 28) & 0xF
        return "lt" if field & 8 else "gt" if field & 4 else "eq" if field & 2 else "so"

    # --- running ---
    def trap(self, address: int, fn: Callable[["Emu"], None]) -> None:
        """When execution reaches `address`, run fn(emu), then return to LR as if the function returned.

        The first instruction is replaced by `blr` and `fn` runs just before it, so the original body never executes.
        """
        self.load(address, BLR)
        self.uc.hook_add(UC_HOOK_CODE, lambda uc, addr, size, data: fn(self), None, address, address)

    def call(self, address: int, *args: int, regs: Mapping[int | str, int] | None = None,
             stop: int | Iterable[int] | None = None, max_insns: int = 500_000) -> int:
        """Run from `address` until PC reaches the return sentinel or one of the `stop` addresses; return r3.

        `emu.pc` afterwards tells which address ended the run (the stop address itself is not executed).
        """
        if len(args) > 8:
            raise ValueError("at most 8 register arguments (r3 to r10)")
        stops = {stop} if isinstance(stop, int) else set(stop or ())
        self.set_reg(1, STACK_TOP)
        self.set_reg(2, R2)
        self.set_reg(13, R13)
        self.set_reg("lr", SENTINEL)
        for i, a in enumerate(args):
            self.set_reg(3 + i, a)
        for k, v in (regs or {}).items():
            self.set_reg(k, v)
        handles = [self.uc.hook_add(UC_HOOK_CODE, lambda uc, addr, size, data: uc.emu_stop(), None, a, a) for a in stops]
        try:
            self.uc.emu_start(address, SENTINEL, count=max_insns)
        except UcError as e:
            raise RuntimeError(f"emulation fault at pc={self.pc:#010x}: {e}") from e
        finally:
            for h in handles:
                self.uc.hook_del(h)
        if self.pc != SENTINEL and self.pc not in stops:
            raise EmuTimeout(f"stopped at {self.pc:#010x} after {max_insns} instructions")
        return self.reg(3)
