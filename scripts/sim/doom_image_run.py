"""Roda o binário do DOOM da placa no topo de simulação da plataforma.

Copie este arquivo para `tests/python/unittests/rtl/` do Insper-RISC-V e
use a entrada `DoomImageRun` do tests.json (ver docs/pt-br/PLACA.md). A
BOOT_MEMORY e o carregador da memória de instruções são os de
verdade; a SDRAM já traz o binário e a campainha (gen_sim_images.py).

O teste deixa o núcleo rodar DOOM_RUN_CYCLES ciclos do clock base (o
núcleo anda a um terço dele), lê a JTAG UART como o console da placa,
grava o texto em DOOM_UART_OUT e confere que DOOM_EXPECT (texto separado
por "|") aparece nele. Com DOOM_RESULT_WORD (índice de palavra da SDRAM
do bloco de resultado) lê também esse bloco e confere a magia. O módulo
é independente do testbench do C do Insper-RISC-V (que exige o
riscv_tools).
"""

import logging
import os
from pathlib import Path
from typing import Any

import cocotb
from cocotb.triggers import ClockCycles, Timer
from tests.python.unittests.rtl.de0_cv_sim_top import sdram_word, start
from tests.python.utils.checks import check

RESULT_MAGIC = 0x53455244
HALF_TCK_NS = 40
# Bits do registrador de varredura da UART: 32 de dados e 3 de contagem.
UART_SCAN_BITS = 48
UART_COUNT_SHIFT = 32
UART_COUNT_MASK = 7
BYTE_BITS = 8
BYTE_MASK = 0xFF
DEFAULT_RUN_CYCLES = "3000000"
SETTLE_CYCLES = 2000
RESULT_WORDS = 11

LOG = logging.getLogger("cocotb.doom_image_run")


def cases(_build_dir: Path) -> list[dict[str, Any]]:
    """Define uma simulação sem arquivo de ondas (encheria o disco).

    Parameters
    ----------
    _build_dir : Path
        Pasta de build, sem uso aqui.

    Returns
    -------
    list[dict[str, Any]]
        Os parâmetros da única simulação.
    """
    return [{"wave": False}]


def uart_states(dut: Any, **states: bool) -> None:
    """Dirige os estados de varredura da UART JTAG.

    Parameters
    ----------
    dut : Any
        O topo simulado.
    **states : bool
        Estados em nível alto (`cdr`, `sdr`, `udr`, `uir`); os que
        faltam ficam em nível baixo.
    """
    for name in ("cdr", "sdr", "udr", "uir"):
        getattr(dut, f"i_uart_state_{name}").value = int(
            states.get(name, False)
        )


async def uart_tck(dut: Any, **states: bool) -> None:
    """Dá um pulso no clock do Virtual JTAG da UART.

    Parameters
    ----------
    dut : Any
        O topo simulado.
    **states : bool
        Estados em nível alto durante o pulso.
    """
    uart_states(dut, **states)
    for level in (0, 1):
        dut.i_uart_tck.value = level
        await Timer(HALF_TCK_NS, unit="ns")
    dut.i_uart_tck.value = 0
    uart_states(dut)


async def uart_scan(dut: Any) -> list[int]:
    """Varre o registrador da UART uma vez.

    Parameters
    ----------
    dut : Any
        O topo simulado.

    Returns
    -------
    list[int]
        Os bytes que o núcleo enviou.
    """
    await uart_tck(dut, cdr=True)
    out = 0
    for i in range(UART_SCAN_BITS):
        dut.i_uart_tdi.value = 0
        await Timer(1, unit="ns")
        out |= int(dut.o_uart_tdo.value) << i
        await uart_tck(dut, sdr=True)
    await uart_tck(dut, udr=True)
    count = (out >> UART_COUNT_SHIFT) & UART_COUNT_MASK
    return [(out >> (BYTE_BITS * i)) & BYTE_MASK for i in range(count)]


async def uart_console(
    dut: Any, received: list[int], stop: list[bool]
) -> None:
    """Varre a UART até mandarem parar, sempre terminando uma varredura.

    Parameters
    ----------
    dut : Any
        O topo simulado.
    received : list[int]
        Bytes recebidos, acrescentados no lugar.
    stop : list[bool]
        Sinal de parada; o primeiro item em verdadeiro encerra.
    """
    dut.i_uart_ir_in.value = 1
    await uart_tck(dut, uir=True)
    while not stop[0]:
        received.extend(await uart_scan(dut))


async def log_probe_words(dut: Any) -> None:
    """Registra as palavras da SDRAM listadas em DOOM_PROBE_WORDS.

    Parameters
    ----------
    dut : Any
        O topo simulado.
    """
    for word in filter(
        None, os.environ.get("DOOM_PROBE_WORDS", "").split(",")
    ):
        LOG.info(
            "SDRAM word %s = %#010x", word, await sdram_word(dut, int(word, 0))
        )


async def check_result_block(dut: Any, result_word: str) -> None:
    """Lê o bloco de resultado da SDRAM e confere a magia.

    Parameters
    ----------
    dut : Any
        O topo simulado.
    result_word : str
        Índice de palavra do bloco de resultado.
    """
    base = int(result_word, 0)
    words = [await sdram_word(dut, base + i) for i in range(RESULT_WORDS)]
    LOG.info("result block: %s", [f"{w:08x}" for w in words])
    check(words[0] == RESULT_MAGIC, f"result magic {words[0]:#x}")


@cocotb.test()
async def test_the_doom_image_boots_and_prints_on_the_uart(dut: Any) -> None:
    """A imagem salta do carregador, roda e escreve na JTAG UART.

    Parameters
    ----------
    dut : Any
        O topo simulado.
    """
    await start(dut)
    received: list[int] = []
    stop = [False]
    cocotb.start_soon(uart_console(dut, received, stop))
    await ClockCycles(
        dut.i_clk,
        int(os.environ.get("DOOM_RUN_CYCLES", DEFAULT_RUN_CYCLES)),
    )
    stop[0] = True
    await ClockCycles(dut.i_clk, SETTLE_CYCLES)
    LOG.info("pc of the instruction fetch: %s", dut.if_addr.value)
    await log_probe_words(dut)
    text = bytes(received).decode("ascii", errors="replace")
    out = os.environ.get("DOOM_UART_OUT")
    if out:
        Path(out).write_text(text, encoding="utf-8")
    LOG.info("UART (%d bytes):\n%s", len(text), text)
    for needle in filter(None, os.environ.get("DOOM_EXPECT", "").split("|")):
        check(needle in text, f"{needle!r} not in the UART text")
    result_word = os.environ.get("DOOM_RESULT_WORD")
    if result_word:
        await check_result_block(dut, result_word)
