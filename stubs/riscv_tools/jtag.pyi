"""Stub mínimo do enlace JTAG do riscv_tools."""

from dataclasses import dataclass

@dataclass(frozen=True)
class JtagLink:
    hardware_name: str
    device_name: str
    sdram_instance: int = 0
    display_digits: int = 6
