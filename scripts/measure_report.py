"""Calcula o CPI por janela de quadros do bloco de medição da placa.

O texto de ajuda da linha de comando está na constante ``DESCRIPTION``.
"""

import argparse
import re
import sys
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

# Texto de ajuda do argparse (o espaço em branco é normalizado por ele).
DESCRIPTION = (
    "Calcula o CPI por janela de quadros a partir do bloco de medicao "
    "lido da placa.\n\n"
    "Uso (so a biblioteca padrao, rodar pelo uv):\n\n"
    "    uv run --no-project scripts/measure_report.py MEAS.mif "
    "[--clock-mhz 76.923077]\n\n"
    "MEAS.mif e o dump-data das palavras do bloco de medicao "
    "(port/doom_platform.h): 16 de cabecalho\n"
    "e 16 por instantaneo. Cada par de instantaneos consecutivos e uma "
    "janela; o relatorio traz\n"
    "ciclos, instrucoes, CPI e, com o Zihpm, os eventos por 1000 "
    "instrucoes e os ciclos por quadro.\n"
)

MAGIC = 0x5341454D
HEAD, SNAP = 16, 16
SNAP_USED = 14
HPM_FIRST = 5
EVENTS_FIRST = 4
WORD_BITS = 32
WORD_MASK = 0xFFFFFFFF
MIN_TOTAL_SNAPS = 2
DEFAULT_CLOCK_MHZ = 76.923077
EVENT_NAMES = {
    1: "parada mul/div (ciclos)",
    2: "espera mem. dados ext. (ciclos)",
    3: "desvio/salto tomado",
    4: "acesso desalinhado",
    5: "falha cache de instrucoes",
    6: "falha cache de dados",
    7: "espera mem. instrucoes (ciclos)",
    8: "parada load-use (ciclos)",
    9: "operacao mul/div fundida",
}
LINE = re.compile(r"^\s*([0-9A-Fa-f]+)\s*:\s*([0-9A-Fa-f]+)\s*;")


class Snapshot(NamedTuple):
    """Um instantâneo gravado no bloco de medição."""

    frame: int
    cyc: int
    ins: int
    hpm: list[int]


def read_mif(path: Path) -> dict[int, int]:
    """Lê o .mif do dump-data.

    Parameters
    ----------
    path : Path
        Caminho do arquivo .mif.

    Returns
    -------
    dict[int, int]
        Índice de palavra para valor.
    """
    matches = (LINE.match(text) for text in path.read_text().splitlines())
    return {
        int(found.group(1), 16): int(found.group(2), 16)
        for found in matches
        if found
    }


def read_snapshots(
    words: dict[int, int], count: int, nhpm: int
) -> list[Snapshot]:
    """Extrai os instantâneos do bloco de medição.

    Parameters
    ----------
    words : dict[int, int]
        Palavras do bloco de medição.
    count : int
        Número de instantâneos gravados.
    nhpm : int
        Número de contadores de eventos por instantâneo.

    Returns
    -------
    list[Snapshot]
        Instantâneos em ordem de gravação.
    """
    snaps: list[Snapshot] = []
    for i in range(count):
        base = HEAD + i * SNAP
        raw = [words.get(base + j, 0) for j in range(SNAP_USED)]
        snaps.append(
            Snapshot(
                frame=raw[0],
                cyc=(raw[2] << WORD_BITS) | raw[1],
                ins=(raw[4] << WORD_BITS) | raw[3],
                hpm=raw[HPM_FIRST : HPM_FIRST + nhpm],
            )
        )
    return snaps


def report_window(
    first: Snapshot, second: Snapshot, events: list[int], clock_mhz: float
) -> None:
    """Imprime os números de uma janela entre dois instantâneos.

    Parameters
    ----------
    first : Snapshot
        Instantâneo de início da janela.
    second : Snapshot
        Instantâneo de fim da janela.
    events : list[int]
        Código do evento de cada contador.
    clock_mhz : float
        Frequência do clock em MHz.
    """
    frames = second.frame - first.frame
    cyc = second.cyc - first.cyc
    ins = second.ins - first.ins
    fps = clock_mhz * 1e6 / (cyc / frames)
    print(
        f"\njanela quadros {first.frame}..{second.frame}: ciclos {cyc}, "
        f"instr {ins}, CPI {cyc / ins:.4f}, "
        f"instr/quadro {ins / frames:.0f}, "
        f"ciclos/quadro {cyc / frames:.0f}, fps {fps:.3f}"
    )
    for k, event in enumerate(events):
        delta = (second.hpm[k] - first.hpm[k]) & WORD_MASK
        name = EVENT_NAMES.get(event, f"evento {event}")
        print(
            f"  {name:32} {delta:>12}  "
            f"{delta / ins * 1000:9.2f} /1000 instr  "
            f"{delta / cyc * 100:6.2f} % dos ciclos"
        )


def main() -> int:
    """Imprime a tabela de janelas.

    Returns
    -------
    int
        1 se o bloco não estiver completo, 0 caso contrário.
    """
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    parser.add_argument("mif", type=Path)
    parser.add_argument("--clock-mhz", type=float, default=DEFAULT_CLOCK_MHZ)
    args = parser.parse_args()
    words = read_mif(args.mif)
    if words.get(0, 0) != MAGIC:
        print("magia ausente: o bloco de medicao nao foi gravado")
        return 1
    count, step, nhpm = words[1], words[2], words[3]
    events = [words.get(EVENTS_FIRST + k, 0) for k in range(nhpm)]
    snaps = read_snapshots(words, count, nhpm)
    print(
        f"{count} instantaneos, passo de {step} quadros, "
        f"clock {args.clock_mhz} MHz"
    )
    for first, second in pairwise(snaps):
        report_window(first, second, events, args.clock_mhz)
    if len(snaps) > MIN_TOTAL_SNAPS:
        first, last = snaps[0], snaps[-1]
        cyc, ins = last.cyc - first.cyc, last.ins - first.ins
        print(
            f"\ntotal {first.frame}..{last.frame}: "
            f"CPI {cyc / ins:.4f}, ciclos {cyc}, instr {ins}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
