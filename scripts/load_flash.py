# SPDX-License-Identifier: Apache-2.0
"""Grava o `doom.bin` na memória de instruções pelo Virtual JTAG.

Vale para a DE0-CV e para a DE2-115. O texto de uso completo está em
`USAGE`, impresso quando os argumentos não servem.
"""

import sys
from pathlib import Path

from riscv_tools import ram_load
from riscv_tools.jtag import JtagLink

# O texto de uso é impresso como está, por isso as linhas passam de 72.
USAGE = (
    "Grava o `doom.bin` na memória de instruções (janela da SDRAM) da "
    "DE0-CV ou da DE2-115 pela porta de depuração do Virtual JTAG.\n"
    "\n"
    "Uso, dentro do container `dev_tools` com o Tools do commit "
    "`f7ea593` (ver docs/pt-br/INSTALAR.md):\n"
    "\n"
    "    RV32_SDRAM_DEBUG_INSTANCE=3 python scripts/load_flash.py "
    'build-board/doom.bin "USB-Blaster [3-6]" [PLACA]\n'
    "\n"
    "O primeiro argumento é a imagem, o segundo o nome do cabo que "
    "`jtagconfig` mostra com o IDCODE da placa e o\n"
    "terceiro a placa, `de0-cv` (padrão, IDCODE 02B050DD) ou "
    "`de2-115` (IDCODE 020F70DD). A imagem é a mesma nas duas e\n"
    "entra a partir de 0x1000, a base da memória de instruções, que "
    "fica no topo do chip de SDRAM: byte 0x3C01000 no chip de 64 MiB\n"
    "da DE0-CV e byte 0x7C01000 no de 128 MiB da DE2-115.\n"
    "A gravação relê tudo e termina com `memória de instruções: "
    "conferido` quando a leitura bate com a imagem.\n"
)

# Base da memória de instruções no mapa de endereços do núcleo, onde a
# BOOT salta.
INSTR_BASE = 0x1000
# Instância do Virtual JTAG que leva à porta de depuração da SDRAM.
SDRAM_INSTANCE = 3
# Por placa: o nome do dispositivo na cadeia JTAG e o deslocamento em
# bytes da memória de instruções dentro do chip de SDRAM (os 4 MiB do
# topo).
BOARDS = {
    "de0-cv": ("@1: 5CE(BA4|FA4) (0x02B050DD)", 0x3C01000),
    "de2-115": ("@1: 10CL120(Y|Z)/EP3C120/.. (0x020F70DD)", 0x7C01000),
}
# Argumentos sem a placa (script, imagem, cabo) e com ela.
ARGC_NO_BOARD = 3
ARGC_WITH_BOARD = 4
BYTES_PER_WORD = 4


def main(argv: list[str]) -> int:
    """Grava a imagem `argv[1]` pelo cabo `argv[2]` na placa `argv[3]`.

    Parameters
    ----------
    argv : list[str]
        Argumentos: o script, a imagem, o cabo e, opcional, a placa.

    Returns
    -------
    int
        Código de saída: 0 se gravou, 2 se os argumentos não servem.
    """
    board = argv[3] if len(argv) == ARGC_WITH_BOARD else "de0-cv"
    if len(argv) not in (ARGC_NO_BOARD, ARGC_WITH_BOARD) or (
        board not in BOARDS
    ):
        print(USAGE, file=sys.stderr)
        return 2
    device, chip_byte = BOARDS[board]
    link = JtagLink(
        hardware_name=argv[2],
        device_name=device,
        sdram_instance=SDRAM_INSTANCE,
    )
    segment = ram_load.segment_from_file(
        "memória de instruções", Path(argv[1]), INSTR_BASE
    )
    options = ram_load.LoadOptions(
        verify=True, chip_words=chip_byte // BYTES_PER_WORD, report=print
    )
    ram_load.load_ram(link, [segment], INSTR_BASE, None, options)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
