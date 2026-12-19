#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: Apache-2.0
# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
"""Monta a imagem da placa e imprime os comandos para usá-la.

Gera build-board/doom.bin (TARGET=board) e imprime os comandos exatos do
``riscv-tools`` para carregar, acompanhar e conferir a execução na
DE0-CV. Não toca a placa: só compila e escreve texto.

Uso: uv run scripts/image.py

Variáveis: INSPER_RISCV (raiz de um clone completo do Insper-RISC-V, que
o riscv-tools usa como --root; padrão $HOME/Insper-RISC-V), OPT (padrão
-O3 -funroll-loops -flto) e PLATFORM_DIR (repassadas ao build.py).
MENU=1 (com VIDEO=1 e INTERACTIVE=1) monta o menu com as WADs da pasta
de ``fetch.py --wad-dir`` (WAD_SET escolhe os jogos).
"""

import os
import sys
from pathlib import Path

from buildenv import env, is_on, parse_shell_vars, run

ROOT = Path(__file__).resolve().parent.parent
OUT = "build-board"
# A imagem da placa sai com -O3 -funroll-loops -flto por padrão: no
# Spike isso corta 6,4% das instruções por quadro do timedemo (de
# 1.722.158 para 1.612.385) com o mesmo CRC-32 dos quadros; OPT escolhe
# outro nível.
DEFAULT_OPT = "-O3 -funroll-loops -flto"
# A imagem vai para a memória de instruções (uma janela da SDRAM,
# ligada a partir de 0x1000, 4 MiB menos 4 KiB).
INSTR_BASE = 0x1000
INSTR_END = 0x400000
WORD_BYTES = 4
RT = (
    'riscv-tools --root "$INSPER_RISCV" '
    "--config src/cyclone-v/doom/config.yaml"
)

TEMPLATE = """\
Imagem: build-board/doom.bin ({bin_size} bytes, para a memória de
instruções em {flash}: codigo, constantes e valores iniciais de .data)
Mapa da SDRAM: {label} em {wad_addr} ({wad_bytes} bytes), framebuffer em
{fb_addr}, heap desde {heap_start},
resultado em {result_addr} (palavra {res_word} do chip).

Com a placa programada com o .sof da plataforma doom (sem FLASH emulada nem
carregador: a memoria de instrucoes e uma janela da SDRAM) e
INSPER_RISCV apontando para o clone do Insper-RISC-V:

1. Carregar a WAD na memoria de dados pela porta de depuracao e depois a
   imagem na memoria de instrucoes, que prende o nucleo, grava, confere o
   CRC-32 na placa e solta o nucleo (a BOOT salta para 0x1000):
   {rt} load-data {wad_file} --address {wad_addr} --no-launch
   {rt} load-instr --image build-board/doom.bin --address {flash}

   Com SDFS=fatfs (sdcard_FatFs): o cartao e um FAT32 comum (cluster de 32 KB
   ou mais) com DOOM.WAD, DOOM2.WAD, PLUTONIA.WAD e TNT.WAD na raiz e as fases
   na pasta MASTER, copiados pelo explorador de arquivos, sem sdwrite.py;
   carregue so o jogo: {rt} load-data build-board/doom.bin

   Com o cartao microSD cru (SD=load ou SD=demand no build): grave o wads.bin
   no cartao (scripts/sdwrite.py, ensaio com --dry-run) e carregue so o jogo,
   sem --wad (o jogo copia ou le a WAD do cartao):
   {rt} load-data build-board/doom.bin

2. Acompanhar o console pela JTAG UART (o jogo imprime o progresso a cada 100
   quadros e, no fim, repete o resumo a cada 2 s; Ctrl-C encerra):
   {rt} console

3. Com o resumo na tela, ler o bloco de resultado e o framebuffer:
   {rt} dump-data build-board/result.mif --start-word {res_word} --words 16
   {rt} dump-data build-board/fb.mif --start-word {fb_word} --words {fb_words}

4. Conferir contra o Spike (CRC-32 67371a4f) e gerar o PNG do ultimo quadro:
   uv run --no-project scripts/check_result.py build-board/result.mif \\
     --frame build-board/fb.mif --png build-board/frame.png
"""


class ImageError(Exception):
    """Erro que termina o script com a mensagem no stderr."""


def wad_source(values: dict[str, str]) -> tuple[str, str]:
    """Escolhe a WAD que a imagem espera e o rótulo dela no texto.

    Parameters
    ----------
    values : dict[str, str]
        Mapa da SDRAM; recebe o do wads.env no modo menu.

    Returns
    -------
    tuple[str, str]
        O arquivo da WAD e o rótulo.

    Raises
    ------
    ImageError
        Se a doom1.wad faltar fora do modo menu.
    """
    if is_on("MENU"):
        # Menu: as WADs do usuário, juntas em build-board/wads.bin pelo
        # scripts/wads.py, e o mapa que ele calculou.
        values.update(parse_shell_vars(Path(OUT, "wads.env")))
        if env("SDFS", "raw") == "fatfs":
            # sdcard_FatFs: as WADs ficam num FAT32 comum; sem wads.bin.
            return "/dev/null", "cartao FAT32 (FatFs, sem wads.bin)"
        return f"{OUT}/wads.bin", "wads.bin (menu)"
    if not Path("doom1.wad").is_file():
        raise ImageError("doom1.wad ausente: rode fetch.py")
    return "doom1.wad", "doom1.wad"


def check_sizes(values: dict[str, str], wad_file: str, bin_size: int) -> int:
    """Confere os tamanhos da imagem e da WAD.

    Parameters
    ----------
    values : dict[str, str]
        Mapa da SDRAM.
    wad_file : str
        O arquivo da WAD.
    bin_size : int
        Tamanho do doom.bin.

    Returns
    -------
    int
        Tamanho da WAD em bytes.

    Raises
    ------
    ImageError
        Se a imagem passar do fim da memória de instruções ou a WAD
        não tiver o tamanho que o build espera.
    """
    if INSTR_BASE + bin_size > INSTR_END:
        raise ImageError(
            f"o binario ({bin_size} bytes) passa do fim da memória de "
            f"instruções ({INSTR_END:#x})"
        )
    wad_bytes = Path(wad_file).stat().st_size
    # Com WADs só no cartão não há WAD na SDRAM para conferir.
    ondemand = values.get("SD_ONDEMAND") or env("SD_ONDEMAND", "0")
    if ondemand != "1" and wad_bytes != int(values["WAD_SIZE"]):
        raise ImageError(
            f"{wad_file} tem {wad_bytes} bytes e o build espera "
            f"{values['WAD_SIZE']}: rode fetch.py"
        )
    return wad_bytes


def render(
    values: dict[str, str], wad: tuple[str, str], sizes: tuple[int, int]
) -> str:
    """Monta o texto com os comandos do riscv-tools.

    Parameters
    ----------
    values : dict[str, str]
        Mapa da SDRAM.
    wad : tuple[str, str]
        Arquivo e rótulo da WAD.
    sizes : tuple[int, int]
        Tamanho do doom.bin e da WAD, em bytes.

    Returns
    -------
    str
        O texto a imprimir.
    """
    origin = int(values["RAM_ORIGIN"], 0)
    res_word = (int(values["RESULT_ADDR"], 0) - origin) // WORD_BYTES
    fb_word = (int(values["FB_ADDR"], 0) - origin) // WORD_BYTES
    return TEMPLATE.format(
        bin_size=sizes[0],
        flash=f"{INSTR_BASE:#x}",
        label=wad[1],
        wad_file=wad[0],
        wad_addr=values["WAD_ADDR"],
        wad_bytes=sizes[1],
        fb_addr=values["FB_ADDR"],
        heap_start=values["HEAP_START"],
        result_addr=values["RESULT_ADDR"],
        res_word=res_word,
        fb_word=fb_word,
        fb_words=int(values["FB_BYTES"]) // WORD_BYTES,
        rt=RT,
    )


def build_image() -> dict[str, str]:
    """Compila o alvo board e devolve o mapa da SDRAM.

    Returns
    -------
    dict[str, str]
        O mapa lido do scripts/layout.sh.
    """
    values = parse_shell_vars(ROOT / "scripts" / "layout.sh")
    os.environ["OPT"] = env("OPT", DEFAULT_OPT)
    os.environ["TARGET"] = "board"
    os.environ["OUT"] = OUT
    run(["uv", "run", "build.py"])
    return values


def main() -> int:
    """Monta a imagem e imprime os comandos.

    Returns
    -------
    int
        Código de saída do programa.
    """
    os.chdir(ROOT)
    try:
        values = build_image()
        wad = wad_source(values)
        bin_size = Path(OUT, "doom.bin").stat().st_size
        wad_bytes = check_sizes(values, wad[0], bin_size)
    except ImageError as error:
        print(error, file=sys.stderr, flush=True)
        return 1
    print(render(values, wad, (bin_size, wad_bytes)), end="", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
