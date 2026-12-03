# SPDX-License-Identifier: Apache-2.0
"""Grava o `doom.bin` na janela FLASH da SDRAM da DE0-CV ou da DE2-115 pela porta de depuração do Virtual JTAG.

Uso, dentro do container `dev_tools` com o Tools do commit `f7ea593` (ver docs/pt-br/INSTALAR.md):

    RV32_SDRAM_DEBUG_INSTANCE=3 python scripts/load_flash.py build-board/doom.bin "USB-Blaster [3-6]" [PLACA]

O primeiro argumento é a imagem, o segundo o nome do cabo que `jtagconfig` mostra com o IDCODE da placa e o
terceiro a placa, `de0-cv` (padrão, IDCODE 02B050DD) ou `de2-115` (IDCODE 020F70DD). A imagem é a mesma nas duas e
entra a partir de 0x1000, a base da janela FLASH, que fica no topo do chip de SDRAM: byte 0x3C01000 no chip de 64 MiB
da DE0-CV e byte 0x7C01000 no de 128 MiB da DE2-115.
A gravação relê tudo e termina com `flash: conferido` quando a leitura bate com a imagem.
"""

import sys
from pathlib import Path

from riscv_tools import ram_load
from riscv_tools.jtag import JtagLink

# Base da janela FLASH no mapa de endereços do núcleo, onde a BOOT salta.
FLASH_BASE = 0x1000
# Instância do Virtual JTAG que leva à porta de depuração da SDRAM.
SDRAM_INSTANCE = 3
# Por placa: o nome do dispositivo na cadeia JTAG e o deslocamento em bytes da janela FLASH dentro do chip de SDRAM
# (os 4 MiB do topo do chip).
BOARDS = {
    "de0-cv": ("@1: 5CE(BA4|FA4) (0x02B050DD)", 0x3C01000),
    "de2-115": ("@1: 10CL120(Y|Z)/EP3C120/.. (0x020F70DD)", 0x7C01000),
}


def main(argv: list[str]) -> int:
    """Grava a imagem de `argv[1]` pelo cabo `argv[2]` na placa `argv[3]` e devolve o código de saída."""
    board = argv[3] if len(argv) == 4 else "de0-cv"
    if len(argv) not in (3, 4) or board not in BOARDS:
        print(__doc__, file=sys.stderr)
        return 2
    device, chip_byte = BOARDS[board]
    link = JtagLink(
        hardware_name=argv[2], device_name=device, sdram_instance=SDRAM_INSTANCE
    )
    segment = ram_load.segment_from_file("flash", Path(argv[1]), FLASH_BASE)
    options = ram_load.LoadOptions(verify=True, chip_words=chip_byte // 4, report=print)
    ram_load.load_ram(link, [segment], FLASH_BASE, None, options)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
