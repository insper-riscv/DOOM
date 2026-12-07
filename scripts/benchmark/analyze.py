# SPDX-License-Identifier: Apache-2.0
"""Calcula o fps por janela e por quadro dos blocos lidos da placa.

O uso e as descrições dos três dumps estão na constante ``USAGE``,
impressa quando faltam argumentos.
"""

import re
import sys
from itertools import pairwise
from pathlib import Path

# Texto de uso impresso na saída padrão, byte a byte como sempre foi.
USAGE = (
    "Calcula fps por janela e por quadro a partir dos blocos de medicao "
    "lidos da placa.\n"
    "\n"
    "Uso: python analyze.py MEDICAO.mif QUADROS.mif RESULTADO.mif "
    "[PRIMEIRO_QUADRO]\n"
    "\n"
    "MEDICAO.mif   dump do bloco de medicao (instantaneos a cada 100 "
    "quadros; port/doom_platform.h)\n"
    "QUADROS.mif   dump dos ciclos de cada quadro (a partir da palavra "
    "DOOM_MEAS_FRAME_OFF do bloco)\n"
    "RESULTADO.mif dump do bloco de resultado (16 palavras)\n"
    "PRIMEIRO_QUADRO primeiro quadro da analise por quadro (padrao 101, "
    "depois da carga pelo cartao); o\n"
    "                ultimo e o numero de quadros do bloco de resultado\n"
)

MEAS_MAGIC = 0x5341454D
RESULT_MAGIC = 0x53455244
HEAD_WORDS = 16
SNAP_WORDS = 16
CLOCK_HZ = 100e6
TARGET_FPS = 35.0
MIN_ARGS = 4
FIRST_FRAME_ARG = 4
DEFAULT_FIRST_FRAME = 101
NO_LIMIT = 10**9
WINDOW_SIZES = (5, 10, 25)
WORD_BITS = 32
LINE = re.compile(r"\s*([0-9A-Fa-f]+)\s*:\s*([0-9A-Fa-f]{8});")

Snapshot = tuple[int, int, int]


def read_mif(path: Path) -> dict[int, int]:
    """Lê um .mif e devolve o valor de cada palavra por índice.

    Parameters
    ----------
    path : Path
        Caminho do arquivo .mif.

    Returns
    -------
    dict[int, int]
        Mapa do índice da palavra (relativo ao primeiro endereço) para
        o valor de 32 bits.
    """
    words: dict[int, int] = {}
    base: int | None = None
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            match = LINE.match(line)
            if match:
                addr = int(match.group(1), 16)
                if base is None:
                    base = addr
                words[addr - base] = int(match.group(2), 16)
    return words


def snapshots(words: dict[int, int]) -> list[Snapshot]:
    """Lista os instantâneos gravados no bloco de medição.

    Parameters
    ----------
    words : dict[int, int]
        Palavras do bloco de medição.

    Returns
    -------
    list[tuple[int, int, int]]
        Tuplas (quadro, ciclos, instruções) de cada instantâneo.
    """
    if words.get(0) != MEAS_MAGIC:
        return []
    out: list[Snapshot] = []
    for k in range(words.get(1, 0)):
        base = HEAD_WORDS + SNAP_WORDS * k
        out.append(
            (
                words[base],
                (words[base + 2] << WORD_BITS) | words[base + 1],
                (words[base + 4] << WORD_BITS) | words[base + 3],
            )
        )
    return out


def report_windows(snaps: list[Snapshot]) -> None:
    """Imprime o fps de cada janela entre instantâneos.

    Parameters
    ----------
    snaps : list[tuple[int, int, int]]
        Instantâneos em ordem de gravação.
    """
    for first, second in pairwise(snaps):
        cyc = second[1] - first[1]
        frames = second[0] - first[0]
        ins = second[2] - first[2]
        fps = frames * CLOCK_HZ / cyc
        print(
            f"  janela {first[0]}..{second[0]}: {fps:.2f} fps "
            f"(CPI {cyc / ins:.2f})"
        )


def report_frames(words: dict[int, int], first: int, last: int) -> None:
    """Imprime o mínimo por quadro e as piores janelas curtas.

    Também imprime a fração de quadros abaixo de 35 fps.

    Parameters
    ----------
    words : dict[int, int]
        Palavras com os ciclos de cada quadro.
    first : int
        Primeiro quadro da análise (base 1).
    last : int
        Último quadro da análise.
    """
    cycles = [words[i] for i in sorted(words) if words[i] != 0]
    frames = cycles[first - 1 : last]
    if not frames:
        print("  sem dados por quadro")
        return
    fps = [CLOCK_HZ / c for c in frames]
    average = len(frames) * CLOCK_HZ / sum(frames)
    print(
        f"  por quadro ({first}..{first + len(frames) - 1}): "
        f"minimo {min(fps):.1f} fps "
        f"(quadro mais lento {max(frames)} ciclos), media {average:.1f}"
    )
    for size in WINDOW_SIZES:
        if len(frames) >= size:
            worst = max(
                sum(frames[i : i + size])
                for i in range(len(frames) - size + 1)
            )
            print(
                f"  pior janela de {size} quadros: "
                f"{size * CLOCK_HZ / worst:.1f} fps"
            )
    below = sum(1 for f in fps if f < TARGET_FPS)
    print(f"  quadros abaixo de {TARGET_FPS:.0f} fps: {below} de {len(fps)}")


def report_result(words: dict[int, int]) -> None:
    """Imprime a magia, o CRC e a contagem de quadros do resultado.

    Parameters
    ----------
    words : dict[int, int]
        Palavras do bloco de resultado.
    """
    magic = words.get(0, 0)
    state = "ok" if magic == RESULT_MAGIC else "execucao nao terminou"
    print(
        f"  resultado: magia {magic:#x} ({state}), "
        f"crc {words.get(2, 0):#x}, quadros {words.get(3)}"
    )


def main() -> int:
    """Lê os três dumps e imprime o relatório.

    Returns
    -------
    int
        Código de saída, 2 quando faltam argumentos e 0 caso contrário.
    """
    if len(sys.argv) < MIN_ARGS:
        print(USAGE)
        return 2
    first = DEFAULT_FIRST_FRAME
    if len(sys.argv) > FIRST_FRAME_ARG:
        first = int(sys.argv[FIRST_FRAME_ARG])
    report_windows(snapshots(read_mif(Path(sys.argv[1]))))
    result = read_mif(Path(sys.argv[3]))
    report_frames(
        read_mif(Path(sys.argv[2])), first, result.get(3) or NO_LIMIT
    )
    report_result(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
