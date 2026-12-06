"""Stub mínimo dos utilitários comuns dos subcomandos."""

from typing import Any

from riscv_tools.jtag import JtagLink

def jtag_link(cfg: dict[str, Any]) -> JtagLink: ...
