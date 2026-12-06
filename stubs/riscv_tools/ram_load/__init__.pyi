"""Stub mínimo da carga de RAM pelo JTAG do riscv_tools."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from riscv_tools.jtag import JtagLink

@dataclass(frozen=True)
class Segment:
    name: str
    address: int
    data: bytes

@dataclass(frozen=True)
class Launch:
    address: int
    magic: int

@dataclass(frozen=True)
class LoadOptions:
    ram_bytes: int | None = None
    verify: bool = True
    chip_words: int = 0
    report: Callable[[str], None] = ...

def load_ram(
    link: JtagLink,
    segments: Sequence[Segment],
    ram_base: int,
    launch: Launch | None,
    options: LoadOptions | None = None,
) -> None: ...
def segment_from_file(name: str, path: Path, address: int) -> Segment: ...
