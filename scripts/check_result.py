"""Confere o resultado do DOOM lido da placa contra o gabarito do Spike.

O texto de ajuda da linha de comando está na constante ``DESCRIPTION``.
"""

import argparse
import re
import struct
import sys
import zlib
from pathlib import Path

# Texto de ajuda do argparse (o espaço em branco é normalizado por ele).
DESCRIPTION = (
    "Confere o resultado do DOOM lido da placa com o `dump-data` contra o "
    "gabarito do Spike.\n\n"
    "Uso (so a biblioteca padrao, rodar pelo uv):\n\n"
    "    uv run --no-project scripts/check_result.py RESULT.mif "
    "[--frame FB.mif] [--png FB.png]\n\n"
    "RESULT.mif e o dump das 16 palavras do bloco de resultado "
    "(port/doom_platform.h) e FB.mif o\n"
    "dump das 64000 palavras do framebuffer. Termina com 0 so se a magia "
    "confere e o CRC-32 e\n"
    "o do Spike. Com --frame, tambem recalcula o CRC-32 dos bytes lidos e "
    "o compara com o do\n"
    "bloco; com --png, grava a imagem 320x200.\n"
)
# CRC-32 do ultimo quadro do -timedemo demo1 no Spike (XRGB de 32 bits)
EXPECTED_CRC32 = 0x67371A4F
RESULT_MAGIC = 0x53455244
WIDTH, HEIGHT = 320, 200
FIELDS = (
    "magic",
    "exit",
    "crc32",
    "frames",
    "instret_lo",
    "instret_hi",
    "per_frame",
    "fb_addr",
    "ms",
    "cycle_lo",
    "cycle_hi",
)
LINE = re.compile(r"^\s*([0-9A-Fa-f]+)\s*:\s*([0-9A-Fa-f]+)\s*;")
WORD_BITS = 32
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_BIT_DEPTH = 8
PNG_COLOR_TYPE_RGB = 2
BYTE_MASK = 255
RED_SHIFT = 16
GREEN_SHIFT = 8


def read_mif(path: Path) -> dict[int, int]:
    """Lê um .mif do dump-data.

    Parameters
    ----------
    path : Path
        Caminho do arquivo .mif.

    Returns
    -------
    dict[int, int]
        Índice de palavra para o valor de 32 bits.
    """
    words: dict[int, int] = {}
    for line in path.read_text().splitlines():
        match = LINE.match(line)
        if match:
            words[int(match.group(1), 16)] = int(match.group(2), 16)
    return words


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    """Monta um bloco PNG com tamanho, tipo, dados e CRC-32.

    Parameters
    ----------
    tag : bytes
        Tipo do bloco, com quatro bytes.
    data : bytes
        Conteúdo do bloco.

    Returns
    -------
    bytes
        Bloco pronto para ser gravado no arquivo.
    """
    body = tag + data
    return (
        struct.pack(">I", len(data))
        + body
        + struct.pack(">I", zlib.crc32(body))
    )


def write_png(path: Path, pixels: list[int]) -> None:
    """Grava os pixels XRGB (um por palavra) como PNG RGB de 8 bits.

    Só usa o zlib da biblioteca padrão.

    Parameters
    ----------
    path : Path
        Arquivo PNG de saída.
    pixels : list[int]
        Pixels XRGB, um por palavra, em ordem de linha.
    """
    rows = bytearray()
    for y in range(HEIGHT):
        rows.append(0)
        for value in pixels[y * WIDTH : (y + 1) * WIDTH]:
            rows += bytes(
                (
                    (value >> RED_SHIFT) & BYTE_MASK,
                    (value >> GREEN_SHIFT) & BYTE_MASK,
                    value & BYTE_MASK,
                )
            )
    header = struct.pack(
        ">IIBBBBB", WIDTH, HEIGHT, PNG_BIT_DEPTH, PNG_COLOR_TYPE_RGB, 0, 0, 0
    )
    path.write_bytes(
        PNG_SIGNATURE
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(bytes(rows)))
        + _png_chunk(b"IEND", b"")
    )


def read_fields(block: dict[int, int]) -> dict[str, int]:
    """Nomeia as palavras do bloco de resultado.

    Parameters
    ----------
    block : dict[int, int]
        Palavras do bloco, por índice.

    Returns
    -------
    dict[str, int]
        Valor de cada campo de ``FIELDS``, zero quando ausente.
    """
    return dict(
        zip(
            FIELDS,
            (block.get(i, 0) for i in range(len(FIELDS))),
            strict=True,
        )
    )


def report_block(values: dict[str, int]) -> bool:
    """Imprime o bloco de resultado e compara o CRC-32 com o do Spike.

    Parameters
    ----------
    values : dict[str, int]
        Campos do bloco de resultado.

    Returns
    -------
    bool
        True se o CRC-32 do bloco é o do Spike.
    """
    instret = (values["instret_hi"] << WORD_BITS) | values["instret_lo"]
    cycles = (values["cycle_hi"] << WORD_BITS) | values["cycle_lo"]
    cpi = cycles / max(instret, 1)
    print(f"instret = {instret}, ciclos = {cycles}, CPI = {cpi:.3f}")
    crc = values["crc32"]
    if crc == EXPECTED_CRC32:
        print(f"CRC-32 do bloco confere com o Spike: {EXPECTED_CRC32:08x}")
        return True
    print(f"CRC-32 do bloco {crc:08x} difere do Spike {EXPECTED_CRC32:08x}")
    return False


def read_pixels(path: Path) -> list[int] | None:
    """Lê os pixels do framebuffer de um .mif.

    Parameters
    ----------
    path : Path
        Dump-ram do framebuffer.

    Returns
    -------
    list[int] or None
        Os pixels, ou None (após avisar) se faltam palavras.
    """
    frame = read_mif(path)
    count = WIDTH * HEIGHT
    missing = [i for i in range(count) if i not in frame]
    if missing:
        print(
            f"faltam {len(missing)} palavras do framebuffer "
            f"(a primeira: {missing[0]})"
        )
        return None
    return [frame[i] for i in range(count)]


def check_pixels(pixels: list[int], block_crc: int) -> bool:
    """Compara o CRC-32 dos pixels lidos com o do bloco.

    Parameters
    ----------
    pixels : list[int]
        Pixels XRGB do framebuffer.
    block_crc : int
        CRC-32 gravado no bloco de resultado.

    Returns
    -------
    bool
        True se os dois CRC-32 coincidem.
    """
    crc = zlib.crc32(struct.pack(f"<{len(pixels)}I", *pixels))
    if crc == block_crc:
        print(f"CRC-32 do framebuffer lido pelo dump-data confere: {crc:08x}")
        return True
    print(
        f"CRC-32 do framebuffer lido {crc:08x} difere do bloco {block_crc:08x}"
    )
    return False


def parse_args() -> argparse.Namespace:
    """Lê os argumentos da linha de comando.

    Returns
    -------
    argparse.Namespace
        Com ``result``, ``frame`` e ``png``.
    """
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    parser.add_argument("result", type=Path)
    parser.add_argument("--frame", type=Path, default=None)
    parser.add_argument("--png", type=Path, default=None)
    return parser.parse_args()


def main() -> int:
    """Confere o bloco e, se dado, o framebuffer.

    Returns
    -------
    int
        Código de saída, 0 só se tudo confere.
    """
    args = parse_args()
    values = read_fields(read_mif(args.result))
    for name, value in values.items():
        print(f"{name:11} = {value:#010x} ({value})")
    if values["magic"] != RESULT_MAGIC:
        print("magia ausente: o jogo ainda nao terminou (ou nao rodou)")
        return 1
    ok = report_block(values)
    if args.frame is not None:
        pixels = read_pixels(args.frame)
        if pixels is None:
            return 1
        ok = check_pixels(pixels, values["crc32"]) and ok
        if args.png is not None:
            write_png(args.png, pixels)
            print(f"imagem em {args.png}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
