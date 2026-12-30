"""GameCube DOL executable: parse, read and write by virtual address, inject a text section."""
from __future__ import annotations

import struct
from dataclasses import dataclass

N_TEXT, N_DATA = 7, 11
_OFFSETS, _ADDRESSES, _SIZES = 0x00, 0x48, 0x90  # 18 u32 each; text slots first, then data slots
HEADER_SIZE = 0x100
ALIGN = 0x20


@dataclass(frozen=True)
class Section:
    kind: str  # "text" | "data"
    slot: int  # index within its kind (0 to 6 text, 0 to 10 data)
    offset: int
    address: int
    size: int


def _header_index(kind: str, slot: int) -> int:
    return slot if kind == "text" else N_TEXT + slot


def _align_up(n: int, a: int = ALIGN) -> int:
    return (n + a - 1) // a * a


class Dol:
    def __init__(self, data: bytes | bytearray):
        self._data = bytearray(data)
        self.bss_address, self.bss_size, self.entry = struct.unpack_from(">III", self._data, 0xD8)
        self.sections: list[Section] = []
        for kind, count in (("text", N_TEXT), ("data", N_DATA)):
            for slot in range(count):
                i = _header_index(kind, slot)
                offset, address, size = (struct.unpack_from(">I", self._data, base + 4 * i)[0]
                                         for base in (_OFFSETS, _ADDRESSES, _SIZES))
                if size:
                    self.sections.append(Section(kind, slot, offset, address, size))

    @classmethod
    def parse(cls, data: bytes) -> "Dol":
        if len(data) < HEADER_SIZE:
            raise ValueError("not a DOL: shorter than the 0x100 byte header")
        return cls(data)

    def _section_at(self, address: int) -> Section | None:
        for s in self.sections:
            if s.address <= address < s.address + s.size:
                return s
        return None

    def contains(self, address: int) -> bool:
        return self._section_at(address) is not None

    def _span(self, address: int, size: int) -> tuple[Section, int]:
        s = self._section_at(address)
        if s is None or address + size > s.address + s.size:
            raise ValueError(f"{address:#010x}+{size:#x} is not inside one DOL section")
        return s, s.offset + (address - s.address)

    def read(self, address: int, size: int) -> bytes:
        _, off = self._span(address, size)
        return bytes(self._data[off:off + size])

    def read_word(self, address: int) -> int:
        return struct.unpack(">I", self.read(address, 4))[0]

    def write(self, address: int, data: bytes) -> None:
        _, off = self._span(address, len(data))
        self._data[off:off + len(data)] = data

    def add_text_section(self, address: int, data: bytes) -> Section:
        """Append `data` to the file (0x20 aligned, size rounded up to 0x20) as the first free text slot."""
        return self._add_section("text", address, data)

    def add_data_section(self, address: int, data: bytes) -> Section:
        """Same as add_text_section, into the first free data slot."""
        return self._add_section("data", address, data)

    def _add_section(self, kind: str, address: int, data: bytes) -> Section:
        used = {s.slot for s in self.sections if s.kind == kind}
        free = [slot for slot in range(N_TEXT if kind == "text" else N_DATA) if slot not in used]
        if not free:
            raise ValueError(f"no free {kind} section slot")
        size = _align_up(len(data))
        end = address + size
        for s in self.sections:
            if address < s.address + s.size and s.address < end:
                raise ValueError(f"{address:#010x}..{end:#010x} overlaps {s.kind} section {s.slot} at {s.address:#010x}")
        if self.bss_size and address < self.bss_address + self.bss_size and self.bss_address < end:
            raise ValueError(f"{address:#010x}..{end:#010x} overlaps BSS at {self.bss_address:#010x}")
        offset = _align_up(len(self._data))
        self._data.extend(b"\0" * (offset - len(self._data)))
        self._data.extend(data + b"\0" * (size - len(data)))
        sec = Section(kind, free[0], offset, address, size)
        i = _header_index(kind, sec.slot)
        struct.pack_into(">I", self._data, _OFFSETS + 4 * i, offset)
        struct.pack_into(">I", self._data, _ADDRESSES + 4 * i, address)
        struct.pack_into(">I", self._data, _SIZES + 4 * i, size)
        self.sections.append(sec)
        return sec

    def to_bytes(self) -> bytes:
        return bytes(self._data)
