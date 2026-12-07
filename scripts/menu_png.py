# SPDX-License-Identifier: Apache-2.0
"""Converte as telas do menu que o Spike imprimiu em arquivos PNG.

O `MENU_SCRIPT` do build.sh produz o console lido aqui. Cada bloco
`MENUDUMP BEGIN` ... `MENUDUMP END` vira um arquivo `menu-N.png`.
"""

import struct
import sys
import zlib
from pathlib import Path

WIDTH = 320
HEIGHT = 200
PALETTE_SIZE = 256
# Argumentos mínimos: o script, o console do Spike e a pasta de saída.
MIN_ARGS = 3
# Posição do argumento opcional da ampliação.
SCALE_ARG = 3
DEFAULT_SCALE = 2
# Fator que leva um canal de 4 bits (0 a 15) à faixa de 8 bits
# (0 a 255).
NIBBLE_TO_BYTE = 17
NIBBLE_MASK = 0xF
CRC_MASK = 0xFFFFFFFF
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
ZLIB_LEVEL = 9
# Profundidade de 8 bits e tipo de cor 2 (RGB) do cabeçalho IHDR.
BIT_DEPTH = 8
COLOR_RGB = 2

# O texto de uso é impresso como está, por isso as linhas passam de 72.
USAGE = (
    "Converte as telas do menu que o Spike imprimiu (MENU_SCRIPT no "
    "build.sh) em arquivos PNG.\n"
    "\n"
    "Uso: python3 scripts/menu_png.py SAIDA_DO_SPIKE PASTA [AMPLIACAO]\n"
    "\n"
    "Cada bloco `MENUDUMP BEGIN` ... `MENUDUMP END` do console traz 200 "
    "linhas de 320 indices em hexadecimal e 256 linhas\n"
    "com a paleta RGB444 (vermelho nos bits 11:8). O arquivo `menu-N.png` "
    "de cada bloco sai ampliado por AMPLIACAO (2\n"
    "por padrao), com os 4 bits de cada canal levados a 8 bits como faz o "
    "conversor de video da DE0-CV.\n"
)

type Color = tuple[int, int, int]
type Block = tuple[list[bytes], list[Color]]


def _decode_color(value: int) -> Color:
    """Decodifica uma cor RGB444 em RGB de 8 bits por canal.

    Parameters
    ----------
    value : int
        Cor com o vermelho nos bits 11:8.

    Returns
    -------
    tuple[int, int, int]
        Vermelho, verde e azul de 0 a 255.
    """
    red = (value >> 8) & NIBBLE_MASK
    green = (value >> 4) & NIBBLE_MASK
    blue = value & NIBBLE_MASK
    return (
        red * NIBBLE_TO_BYTE,
        green * NIBBLE_TO_BYTE,
        blue * NIBBLE_TO_BYTE,
    )


def read_blocks(text: str) -> list[Block]:
    """Separa os blocos MENUDUMP do console.

    Parameters
    ----------
    text : str
        Saída do console do Spike.

    Returns
    -------
    list[Block]
        Para cada bloco, as linhas de índices e a paleta RGB.
    """
    blocks: list[Block] = []
    lines = [line.strip() for line in text.splitlines()]
    i = 0
    while i < len(lines):
        if lines[i] != "MENUDUMP BEGIN":
            i += 1
            continue
        rows = [bytes.fromhex(lines[i + 1 + y]) for y in range(HEIGHT)]
        palette = [
            _decode_color(int(lines[i + 1 + HEIGHT + k], 16))
            for k in range(PALETTE_SIZE)
        ]
        blocks.append((rows, palette))
        i += 1 + HEIGHT + PALETTE_SIZE + 1
    return blocks


def _chunk(kind: bytes, data: bytes) -> bytes:
    """Monta um chunk PNG com tamanho, tipo, dados e CRC.

    Parameters
    ----------
    kind : bytes
        Tipo de quatro letras do chunk.
    data : bytes
        Conteúdo do chunk.

    Returns
    -------
    bytes
        Chunk completo.
    """
    body = kind + data
    return (
        struct.pack(">I", len(data))
        + body
        + struct.pack(">I", zlib.crc32(body) & CRC_MASK)
    )


def write_png(
    path: Path,
    rows: list[bytes],
    palette: list[Color],
    scale: int,
) -> None:
    """Escreve um PNG RGB de 8 bits, ampliado por scale.

    Parameters
    ----------
    path : Path
        Arquivo PNG de saída.
    rows : list[bytes]
        Linhas de índices da paleta.
    palette : list[Color]
        Paleta RGB de 8 bits por canal.
    scale : int
        Fator de ampliação em cada eixo.
    """
    raw = bytearray()
    for row in rows:
        line = bytearray()
        for index in row:
            line += bytes(palette[index]) * scale
        for _ in range(scale):
            raw += b"\x00" + line

    header = struct.pack(
        ">IIBBBBB",
        WIDTH * scale,
        HEIGHT * scale,
        BIT_DEPTH,
        COLOR_RGB,
        0,
        0,
        0,
    )
    path.write_bytes(
        PNG_SIGNATURE
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(bytes(raw), ZLIB_LEVEL))
        + _chunk(b"IEND", b"")
    )


def main() -> int:
    """Lê o console do Spike e escreve um PNG por tela.

    Returns
    -------
    int
        0 se achou telas, 1 se não achou, 2 se faltaram argumentos.
    """
    if len(sys.argv) < MIN_ARGS:
        print(USAGE)
        return 2
    scale = DEFAULT_SCALE
    if len(sys.argv) > SCALE_ARG:
        scale = int(sys.argv[SCALE_ARG])
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    blocks = read_blocks(
        Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
    )
    for n, (rows, palette) in enumerate(blocks, start=1):
        write_png(out / f"menu-{n}.png", rows, palette, scale)
    print(f"{len(blocks)} telas em {out}")
    return 0 if blocks else 1


if __name__ == "__main__":
    raise SystemExit(main())
