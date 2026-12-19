#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: Apache-2.0
# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
"""Compila a doomgeneric para RV32IM (ilp32) e gera $OUT/doom.elf.

Na placa, gera também $OUT/doom.bin. Reexecuta no container dev_tools, a
menos que já rode nele (scripts/container.py).

MODE escolhe o modo de uso, e as outras variáveis o refinam:

single (padrão)
    Uma só WAD, a doom1.wad shareware embutida ou carregada na
    memória de dados, sem menu nem cartão: serve para rodar o
    -timedemo e as demos, medir o tempo por quadro (MEASURE=1 nos
    alvos layout e board), depurar e otimizar. Com MODE=single escrito,
    MENU, SD, SDFS e ONDEMAND dão erro.
sd
    Todas as WADs no cartão microSD, com o menu de escolha: liga
    TARGET=board, MENU=1, VIDEO=1, INTERACTIVE=1, SD=demand e
    ONDEMAND=1, sem sobrescrever o que você definiu (SDFS=fatfs escolhe
    o cartão FAT32).

TARGET escolhe o build:

spike (padrão)
    WAD embutida no ELF, console HTIF, relógio virtual: o D0.
layout
    Mesmo mapa de memória da placa (WAD em WAD_ADDR, framebuffer em
    FB_ADDR, bloco de resultado em RESULT_ADDR), mas console HTIF e
    relógio virtual: valida no Spike o código e o mapa da placa.
board
    O binário da placa: console pela JTAG UART, DG_GetTicksMs do
    doom_clock.c da plataforma, sem a WAD (ela vai por
    ``load-data --wad``).

Variáveis: TARGET, OPT (padrão -O2), OUT (padrão build, ou
build-$TARGET), RAM_ORIGIN e RAM_LENGTH (ver port/link.ld),
PLATFORM_DIR (pasta da plataforma doom, padrão
Insper-RISC-V/src/cyclone-v/doom, baixada pelo fetch.py; tem de ficar
dentro desta pasta, que o container monta). O mapa da SDRAM está em
scripts/layout.sh, lido por este script.

MENU=1 liga o menu de escolha do jogo antes do DOOM (port/doom_menu.c)
com várias WADs na SDRAM, as suas, de uma pasta (WAD_DIR, ou a que o
``fetch.py --wad-dir`` guardou), no lugar da doom1.wad shareware.
scripts/wads.py junta as WADs em $OUT/wads.bin, escreve a tabela
$OUT/wad_table.h e o mapa da SDRAM $OUT/wads.env, que passa a valer no
lugar do padrão do scripts/layout.sh. WAD_SET escolhe os jogos. Pede
VIDEO=1 e INTERACTIVE=1.

SD=load copia o payload do cartão microSD para a SDRAM no início;
SD=demand lê os blocos do cartão a cada W_ReadLump e pede MENU=1;
os dois só no alvo board. SDFS=raw (padrão) grava o wads.bin cru no
cartão; SDFS=fatfs usa um FAT32 comum lido pelo FatFs (fatfs/, baixado
pelo fetch.py), sem wads.py nem sdwrite.py, e pede SD=demand e MENU=1.
"""

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from scripts.buildenv import (
    BuildError,
    env,
    is_on,
    parse_shell_vars,
    run,
)
from scripts.buildmode import apply_mode, spike_rom_args
from scripts.container import run_in_container

ROOT = Path(__file__).resolve().parent
CC = "riscv32-unknown-elf-gcc"
OBJCOPY = "riscv32-unknown-elf-objcopy"
SIZE = "riscv32-unknown-elf-size"
DG = "doomgeneric/doomgeneric"
DEFAULT_PLATFORM_DIR = "Insper-RISC-V/src/cyclone-v/doom"
DEFAULT_SPIKE_RAM_LENGTH = "0x04000000"
BOARD_TARGETS = ("layout", "board")
# Resolução da doomgeneric.
WIDTH = 320
HEIGHT = 200
SPECS = "--specs=picolibc.specs"
ARCH = ("-march=rv32im_zicsr_zicntr", "-mabi=ilp32")
DEFS = (
    "-DNORMALUNIX",
    "-DLINUX",
    "-D_DEFAULT_SOURCE",
    f"-DDOOMGENERIC_RESX={WIDTH}",
    f"-DDOOMGENERIC_RESY={HEIGHT}",
)
# A doomgeneric é código C89/C99 de terceiros: sem os avisos do projeto.
GAME_FLAGS = ("-std=gnu99", "-w", "-fcommon", "-ffunction-sections")
PORT_FLAGS = ("-std=gnu23", "-Wall", "-Wextra", "-Werror")
# Fontes da porta que entram sempre.
BASE_PORT_SRC = (
    "doom_platform",
    "doom_runtime",
    "doom_wad_mem",
    "doom_fastmem",
    "doom_logo",
)
# Fontes da doomgeneric que o build troca ou não usa.
SKIPPED_SOURCES = ("doomgeneric_xlib", "w_file_stdc")
WAD_SECTIONS = {"spike": ".wad", "layout": ".wadfix"}


@dataclass
class Config:
    """Escolhas do build vindas das variáveis de ambiente.

    Attributes
    ----------
    target : str
        Alvo: spike, layout ou board.
    opt : str
        Opções de otimização do compilador.
    ram_origin : str
        Início da memória de dados no link.
    ram_length : str
        Tamanho da memória de dados no link.
    sd : str
        Modo do cartão SD: vazio, load ou demand.
    sdfs : str
        Sistema de arquivos do cartão: raw ou fatfs.
    """

    target: str
    opt: str
    ram_origin: str
    ram_length: str
    sd: str
    sdfs: str


@dataclass
class Dirs:
    """Pastas e arquivos que o build usa.

    Attributes
    ----------
    out : str
        Pasta de saída.
    platform_dir : str
        Pasta da plataforma doom.
    wad_file : str
        A WAD (ou o wads.bin) que entra no ELF dos alvos do Spike.
    """

    out: str
    platform_dir: str
    wad_file: str = "doom1.wad"

    @property
    def runtime(self) -> str:
        """Pasta do runtime da plataforma."""
        return f"{self.platform_dir}/runtime"


@dataclass
class Flags:
    """Opções de compilação que dependem do alvo e das variáveis.

    Attributes
    ----------
    defs : list[str]
        Definições comuns ao jogo e à porta.
    port_defs : list[str]
        Definições do código da porta.
    link_defs : list[str]
        Opções do linker.
    port_src : list[str]
        Fontes da porta, sem o diretório e a extensão.
    """

    defs: list[str] = field(default_factory=lambda: list(DEFS))
    port_defs: list[str] = field(default_factory=list[str])
    link_defs: list[str] = field(default_factory=list[str])
    port_src: list[str] = field(default_factory=lambda: list(BASE_PORT_SRC))

    def add_port(self, text: str) -> None:
        """Acrescenta definições da porta, separadas por espaço.

        Parameters
        ----------
        text : str
            Texto com as definições, como no `PORT_DEFS` do shell.
        """
        self.port_defs.extend(text.split())

    def add_link(self, text: str) -> None:
        """Acrescenta opções do linker, separadas por espaço.

        Parameters
        ----------
        text : str
            Texto com as opções.
        """
        self.link_defs.extend(text.split())


@dataclass
class Build:
    """Tudo o que as etapas do build compartilham.

    Attributes
    ----------
    config : Config
        Escolhas do build.
    dirs : Dirs
        Pastas e arquivos.
    flags : Flags
        Opções de compilação.
    values : dict[str, str]
        Endereços do mapa da SDRAM (scripts/layout.sh e wads.env).
    """

    config: Config
    dirs: Dirs
    flags: Flags = field(default_factory=Flags)
    values: dict[str, str] = field(default_factory=dict[str, str])


def select_target(values: dict[str, str]) -> tuple[str, str, str]:
    """Escolhe o alvo e os padrões que dependem dele.

    Parameters
    ----------
    values : dict[str, str]
        Valores do scripts/layout.sh.

    Returns
    -------
    tuple[str, str, str]
        O alvo, a pasta de saída e o tamanho da memória de dados.

    Raises
    ------
    BuildError
        Se o alvo for inválido.
    """
    target = env("TARGET", "spike")
    if target == "spike":
        return (
            target,
            env("OUT", "build"),
            env("RAM_LENGTH", DEFAULT_SPIKE_RAM_LENGTH),
        )
    if target in BOARD_TARGETS:
        return (
            target,
            env("OUT", f"build-{target}"),
            env("RAM_LENGTH", values["BOARD_RAM_LENGTH"]),
        )
    raise BuildError(f"TARGET invalido: {target} (spike, layout ou board)")


def validate_sd(target: str) -> tuple[str, str]:
    """Confere SD e SDFS, e liga ONDEMAND para o FatFs.

    Parameters
    ----------
    target : str
        O alvo do build.

    Returns
    -------
    tuple[str, str]
        O modo do cartão (vazio, load ou demand) e o sistema de
        arquivos (raw ou fatfs).

    Raises
    ------
    BuildError
        Se a combinação de variáveis for inválida.
    """
    sd = env("SD")
    if sd == "demand" and not is_on("MENU"):
        raise BuildError(
            "SD=demand pede MENU=1 (o indice do cartao alimenta o menu)"
        )
    if sd not in {"", "load", "demand"}:
        raise BuildError(f"SD invalido: {sd} (load ou demand)")
    sdfs = env("SDFS", "raw")
    if sdfs == "fatfs":
        if sd != "demand" or not is_on("MENU"):
            raise BuildError("SDFS=fatfs pede SD=demand e MENU=1")
        os.environ["ONDEMAND"] = "1"
    elif sdfs != "raw":
        raise BuildError(f"SDFS invalido: {sdfs} (raw ou fatfs)")
    if sd and target != "board":
        raise BuildError(
            f"SD={sd} pede TARGET=board (o periferico SD so existe na placa)"
        )
    return sd, sdfs


def prepare_menu(build: Build) -> None:
    """Gera a tabela de WADs e o mapa da SDRAM do menu (MENU=1).

    Parameters
    ----------
    build : Build
        Estado do build, que recebe o mapa lido do wads.env.

    Raises
    ------
    BuildError
        Se as variáveis do menu forem inválidas.
    """
    if not is_on("MENU"):
        return
    if build.config.target == "spike":
        raise BuildError(
            "MENU=1 pede TARGET=layout ou board (o mapa da SDRAM)"
        )
    if not is_on("VIDEO") or not is_on("INTERACTIVE"):
        raise BuildError("MENU=1 pede VIDEO=1 e INTERACTIVE=1")
    out = build.dirs.out
    Path(out).mkdir(parents=True, exist_ok=True)
    # Com ONDEMAND=1 as WADs ficam só no cartão, todas, sem o limite da
    # SDRAM; sem ONDEMAND o conjunto tem de caber na SDRAM.
    if is_on("ONDEMAND") and build.config.sd != "demand":
        raise BuildError("ONDEMAND=1 pede SD=demand")
    if build.config.sdfs == "fatfs":
        # Sem WADs no build: o mapa e a tabela vazia vêm do shell.
        run(["bash", "scripts/fatfs_layout.sh", out])
        build.dirs.wad_file = "/dev/null"
    else:
        run(["uv", "run", "scripts/wads.py", out])
        build.dirs.wad_file = f"{out}/wads.bin"
    build.values.update(parse_shell_vars(Path(out) / "wads.env"))


def framebuffer_address(build: Build) -> str:
    """Escolhe o endereço do quadro, na SDRAM ou na janela scratch.

    Com FB_SCRATCH=1 (só nos alvos layout e board, com VIDEO=1) o quadro
    indexado de 320x200 fica na janela scratch da cache de dados, e não
    na SDRAM, para as escritas de 1 B por pixel não irem à SDRAM. Pede a
    plataforma com scratch_kib: 64 em scratch_base: 0x43BD0000.

    Parameters
    ----------
    build : Build
        Estado do build.

    Returns
    -------
    str
        O endereço do quadro.

    Raises
    ------
    BuildError
        Se FB_SCRATCH=1 for pedido com variáveis incompatíveis.
    """
    values = build.values
    if not is_on("FB_SCRATCH"):
        return values["FB_ADDR"]
    if build.config.target == "spike":
        raise BuildError(
            "FB_SCRATCH=1 pede TARGET=layout ou board (o mapa da SDRAM)"
        )
    if not is_on("VIDEO"):
        raise BuildError(
            "FB_SCRATCH=1 pede VIDEO=1 (o quadro XRGB de "
            f"{values['FB_BYTES']} B nao cabe nos "
            f"{values['FB_SCRATCH_BYTES']} B do scratch)"
        )
    indexed = int(values["FB_INDEXED_BYTES"])
    scratch = int(values["FB_SCRATCH_BYTES"])
    if indexed > scratch:
        raise BuildError(
            f"o quadro indexado ({indexed} B) nao cabe no scratch "
            f"({scratch} B)"
        )
    return values["FB_SCRATCH_ADDR"]


def apply_target(build: Build) -> None:
    """Define os endereços do código da porta nos alvos da placa.

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    flags = build.flags
    values = build.values
    flags.add_port(f"-DDOOM_RESULT_ADDR={values['RESULT_ADDR']}")
    fb_place = framebuffer_address(build)
    if build.config.target in BOARD_TARGETS:
        flags.add_port(
            f"-DDOOM_FB_ADDR={fb_place} "
            f"-DDOOM_WAD_ADDR={values['WAD_ADDR']} "
            f"-DDOOM_WAD_SIZE={values['WAD_SIZE']}"
        )
        flags.add_link(
            f"-Wl,--defsym=WAD_ADDR={values['WAD_ADDR']} "
            f"-Wl,--defsym=HEAP_START={values['HEAP_START']}"
        )
    if build.config.target == "board":
        flags.add_port(
            f"-DDOOM_CONSOLE_UART -DDOOM_PLATFORM_CLOCK -I{build.dirs.runtime}"
        )


def apply_measure(build: Build) -> None:
    """Liga a medição de CPI (MEASURE=1).

    Parameters
    ----------
    build : Build
        Estado do build.

    Raises
    ------
    BuildError
        Se o alvo for o spike.
    """
    if not is_on("MEASURE"):
        return
    if build.config.target == "spike":
        raise BuildError(
            "MEASURE=1 pede TARGET=layout ou board (o mapa da SDRAM)"
        )
    flags = build.flags
    flags.add_port(
        f"-DDOOM_MEASURE -DDOOM_MEASURE_ADDR={build.values['MEASURE_ADDR']}"
    )
    if build.config.target == "board":
        flags.add_port("-DDOOM_MEASURE_HPM")
    stop = env("MEASURE_STOP")
    if stop:
        flags.add_port(f"-DDOOM_MEASURE_STOP={stop}")


def apply_video(build: Build) -> None:
    """Liga o vídeo indexado (VIDEO=1) e as opções que dependem dele.

    Parameters
    ----------
    build : Build
        Estado do build.

    Raises
    ------
    BuildError
        Se o alvo for o spike.
    """
    if not is_on("VIDEO"):
        return
    if build.config.target == "spike":
        raise BuildError(
            "VIDEO=1 pede TARGET=layout ou board (o mapa da SDRAM)"
        )
    flags = build.flags
    flags.defs.append("-DCMAP256")
    flags.add_port(f"-DDOOM_VSTAT_ADDR={build.values['VSTAT_ADDR']}")
    flags.port_src.extend(["doom_kbd", "doom_video"])
    # W A S D movem o jogador (port/doom_kbd.c, __wrap_I_InitInput).
    flags.add_link("-Wl,--wrap=I_InitInput")
    if build.config.target == "board":
        flags.add_port("-DDOOM_VIDEO")
    # Com MEASURE=1 a espera pelo vertical e o CRC valem 0, salvo se
    # definidos: a medição de CPI não pode incluí-los.
    vsync = env("VSYNC")
    crc_frames = env("VCRC_FRAMES")
    if is_on("MEASURE"):
        vsync = vsync or "0"
        crc_frames = crc_frames or "0"
    if is_on("PROFILE"):
        flags.add_port("-DDOOM_PROFILE")
        flags.add_link("-Wl,--wrap=I_FinishUpdate")
    if (vsync or "1") == "0":
        flags.add_port("-DDOOM_VIDEO_NOVSYNC")
    if crc_frames:
        flags.add_port(f"-DDOOM_VCRC_FRAMES={crc_frames}u")


def apply_sd(build: Build) -> None:
    """Liga o cartão SD (SD=load ou SD=demand).

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    flags = build.flags
    if build.config.sd == "load":
        flags.add_port("-DDOOM_SD_LOAD")
        flags.port_src.append("doom_sd")
    elif build.config.sd == "demand":
        flags.add_port("-DDOOM_SD_DEMAND")
        if is_on("ONDEMAND"):
            flags.add_port("-DDOOM_SD_ONLY")
        flags.port_src.append("doom_sd")
        if build.config.sdfs == "fatfs":
            flags.add_port("-DDOOM_SD_FATFS -Ifatfs/source")
            flags.port_src.extend(["doom_fatfs", "doom_diskio"])


def apply_menu(build: Build) -> None:
    """Liga o menu de escolha do jogo (MENU=1).

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    if not is_on("MENU"):
        return
    flags = build.flags
    flags.add_port(f"-DDOOM_MENU -I{build.dirs.out}")
    # MENU_AUTO=1: abre o primeiro jogo e roda o -timedemo demo1.
    if is_on("MENU_AUTO"):
        flags.add_port(
            "-DDOOM_MENU_AUTO "
            f"-DDOOM_MENU_AUTO_GAME={env('MENU_AUTO_GAME', '0')} "
            f'-DDOOM_MENU_AUTO_DEMO="{env("MENU_AUTO_DEMO", "demo1")}"'
        )
    flags.port_src.append("doom_menu")
    # MENU_SCRIPT roda um roteiro de teclas no lugar do teclado e
    # termina na escolha; MENU_STOP=0 segue para o jogo.
    script = env("MENU_SCRIPT")
    if script:
        flags.add_port(f'-DDOOM_MENU_SCRIPT="{script}" -DDOOM_MENU_DUMP')
        if env("MENU_STOP", "1") != "0":
            flags.add_port("-DDOOM_MENU_STOP")


def apply_interactive(build: Build) -> None:
    """Liga o modo interativo (INTERACTIVE=1).

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    if not is_on("INTERACTIVE"):
        return
    # Quit Game e o fim por erro reiniciam o programa, com o .data
    # guardado em DOOM_DATA_BACKUP_ADDR.
    build.flags.add_port(
        "-DDOOM_INTERACTIVE -DDOOM_DATA_BACKUP_ADDR="
        f"{build.values['DATA_BACKUP_ADDR']}"
    )
    idle = env("IDLE_MS")
    if idle:
        build.flags.add_port(f"-DDOOM_IDLE_RESET_MS={idle}u")


def apply_hud(build: Build) -> None:
    """Liga o HUD de FPS no canto da tela.

    Sem `HUD`, o padrão é ligado no modo interativo com vídeo e
    desligado nas medições, que não podem ter o desenho no quadro.
    `HUD=1` (ou `force`) liga o HUD também numa medição, e o contador
    aparece nas demos do menu; o CRC-32 do último quadro muda, pois o
    contador fica desenhado no quadro.

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    hud = env("HUD")
    if hud:
        wanted = hud in ("1", "force")
    else:
        wanted = is_on("INTERACTIVE") and not is_on("MEASURE")
    if is_on("VIDEO") and wanted:
        build.flags.add_port("-DDOOM_FPS_HUD")


def apply_testkeys(build: Build) -> None:
    """Injeta teclas de teste (TESTKEYS, só no layout com vídeo).

    Parameters
    ----------
    build : Build
        Estado do build.

    Raises
    ------
    BuildError
        Se o alvo não for o layout ou faltar o vídeo.
    """
    keys = env("TESTKEYS", "0")
    if keys == "0":
        return
    if build.config.target != "layout" or not is_on("VIDEO"):
        raise BuildError("TESTKEYS pede TARGET=layout e VIDEO=1")
    build.flags.add_port(f"-DDOOM_TEST_KEYS={keys}")
    build.flags.add_link("-Wl,--wrap=G_BuildTiccmd")


def check_sources(build: Build) -> None:
    """Confere que a doomgeneric, a WAD e o runtime foram baixados.

    Parameters
    ----------
    build : Build
        Estado do build.

    Raises
    ------
    BuildError
        Se faltar algum dos arquivos.
    """
    wad_file = build.dirs.wad_file
    if not Path(DG, "Makefile").is_file() or not Path(wad_file).exists():
        raise BuildError(f"doomgeneric/ ou {wad_file} ausente: rode fetch.py")
    runtime = build.dirs.runtime
    if (
        build.config.target == "board"
        and not Path(runtime, "doom_clock.c").is_file()
    ):
        raise BuildError(
            f"{runtime}/doom_clock.c ausente: rode fetch.py "
            "(ou defina PLATFORM_DIR)"
        )


def to_c_source(item: str) -> str:
    """Troca a extensão `.o` de um item do Makefile por `.c`.

    Parameters
    ----------
    item : str
        Nome do objeto no Makefile.

    Returns
    -------
    str
        O nome da fonte, igual ao item se ele não termina em `.o`.
    """
    if item.endswith(".o"):
        return item.removesuffix(".o") + ".c"
    return item


def game_sources() -> list[str]:
    """Lê do Makefile da doomgeneric a lista de fontes do jogo.

    Sem o backend xlib e sem o w_file_stdc.c, trocado por
    port/doom_wad_mem.c.

    Returns
    -------
    list[str]
        Fontes `.c`, na ordem do Makefile.
    """
    sources: list[str] = []
    prefix = "SRC_DOOM = "
    for line in Path(DG, "Makefile").read_text(encoding="utf-8").splitlines():
        if not line.startswith(prefix):
            continue
        sources.extend(
            to_c_source(item)
            for item in line.removeprefix(prefix).split()
            if not any(skipped in item for skipped in SKIPPED_SOURCES)
        )
    return sources


def common_args(config: Config) -> list[str]:
    """Monta o começo comum de toda chamada do compilador.

    Parameters
    ----------
    config : Config
        Escolhas do build.

    Returns
    -------
    list[str]
        Especificações, arquitetura e otimização.
    """
    return [CC, SPECS, *ARCH, *config.opt.split()]


def compile_game(build: Build) -> None:
    """Compila as fontes da doomgeneric, sem os avisos do projeto.

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    head = [*common_args(build.config), *GAME_FLAGS, *build.flags.defs]
    for source in game_sources():
        name = PurePosixPath(source.removesuffix(".c")).name
        run(
            [
                *head,
                f"-I{DG}",
                "-c",
                f"{DG}/{source}",
                "-o",
                f"{build.dirs.out}/obj/{name}.o",
            ]
        )


def compile_port(build: Build) -> None:
    """Compila o código da porta, com os avisos estritos do projeto.

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    head = [
        *common_args(build.config),
        *PORT_FLAGS,
        *build.flags.defs,
        *build.flags.port_defs,
    ]
    for name in build.flags.port_src:
        run(
            [
                *head,
                f"-I{DG}",
                "-Iport",
                "-c",
                f"port/{name}.c",
                "-o",
                f"{build.dirs.out}/obj/{name}.o",
            ]
        )


def compile_fatfs(build: Build) -> None:
    """Compila o ff.c do FatFs (SDFS=fatfs), código de terceiros.

    O ffconf.h é o da porta (port/ffconf.h).

    Parameters
    ----------
    build : Build
        Estado do build.

    Raises
    ------
    BuildError
        Se o fatfs/source/ff.c não foi baixado.
    """
    if build.config.sdfs != "fatfs":
        return
    if not Path("fatfs/source/ff.c").is_file():
        raise BuildError("fatfs/source/ff.c ausente: rode fetch.py")
    run(
        [
            *common_args(build.config),
            "-std=gnu99",
            "-w",
            "-ffunction-sections",
            "-Iport",
            "-Ifatfs/source",
            "-c",
            "fatfs/source/ff.c",
            "-o",
            f"{build.dirs.out}/obj/ff.o",
        ]
    )


def compile_clock(build: Build) -> None:
    """Compila o relógio da plataforma, do repositório Insper-RISC-V.

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    if build.config.target != "board":
        return
    runtime = build.dirs.runtime
    run(
        [
            *common_args(build.config),
            *PORT_FLAGS,
            f"-I{runtime}",
            "-c",
            f"{runtime}/doom_clock.c",
            "-o",
            f"{build.dirs.out}/obj/doom_clock.o",
        ]
    )


def embed_wad(build: Build) -> None:
    """Põe a WAD no ELF, só nos alvos do Spike.

    No spike fica na seção .wad, logo depois do código; no layout, na
    seção .wadfix, que o linker põe em WAD_ADDR (a mesma posição em que
    a placa a recebe).

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    section = WAD_SECTIONS.get(build.config.target)
    if section is None:
        return
    run(
        [
            OBJCOPY,
            "-I",
            "binary",
            "-O",
            "elf32-littleriscv",
            "-B",
            "riscv:rv32",
            "--rename-section",
            f".data={section},alloc,load,readonly,data,contents",
            build.dirs.wad_file,
            f"{build.dirs.out}/obj/wad.o",
        ]
    )


def link(build: Build) -> None:
    """Liga os objetos no doom.elf.

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    out = build.dirs.out
    objects = sorted(Path(out, "obj").glob("*.o"))
    run(
        [
            *common_args(build.config),
            "-T",
            "port/link.ld",
            f"-Wl,--defsym=RAM_ORIGIN={build.config.ram_origin}",
            f"-Wl,--defsym=RAM_LENGTH={build.config.ram_length}",
            *spike_rom_args(build.config.target),
            *build.flags.link_defs,
            "-Wl,--wrap=M_FileExists",
            "-Wl,--wrap=I_Quit",
            "-Wl,--gc-sections",
            f"-Wl,-Map={out}/doom.map",
            *(f"{out}/obj/{item.name}" for item in objects),
            "-lm",
            "-o",
            f"{out}/doom.elf",
        ]
    )


def finish(build: Build) -> None:
    """Mostra o tamanho das seções e gera o binário da placa.

    O binário da placa tem só o código, as constantes e os dados
    iniciais, a partir de RAM_ORIGIN.

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    out = build.dirs.out
    run([SIZE, "-A", f"{out}/doom.elf"])
    if build.config.target == "board":
        run([OBJCOPY, "-O", "binary", f"{out}/doom.elf", f"{out}/doom.bin"])
        run(["ls", "-l", f"{out}/doom.bin"])


def configure() -> Build:
    """Lê as variáveis de ambiente e o mapa da SDRAM.

    Returns
    -------
    Build
        O estado inicial do build, já com as definições do alvo.

    Raises
    ------
    BuildError
        Se alguma variável for inválida.
    """
    apply_mode()
    values = parse_shell_vars(ROOT / "scripts" / "layout.sh")
    target, out, ram_length = select_target(values)
    sd, sdfs = validate_sd(target)
    config = Config(
        target,
        env("OPT", "-O2"),
        values["RAM_ORIGIN"],
        ram_length,
        sd,
        sdfs,
    )
    platform_dir = env("PLATFORM_DIR", DEFAULT_PLATFORM_DIR)
    return Build(config, Dirs(out, platform_dir), values=values)


def prepare(build: Build) -> None:
    """Prepara as opções de compilação do alvo e das variáveis.

    Parameters
    ----------
    build : Build
        Estado do build.
    """
    prepare_menu(build)
    check_sources(build)
    Path(build.dirs.out, "obj").mkdir(parents=True, exist_ok=True)
    for stale in Path(build.dirs.out, "obj").glob("*.o"):
        stale.unlink()
    apply_target(build)
    apply_measure(build)
    apply_video(build)
    apply_sd(build)
    apply_menu(build)
    apply_interactive(build)
    apply_hud(build)
    apply_testkeys(build)


def main(args: list[str]) -> int:
    """Executa o build inteiro.

    Parameters
    ----------
    args : list[str]
        Argumentos da linha de comando, repassados ao container.

    Returns
    -------
    int
        Código de saída do programa.
    """
    os.chdir(ROOT)
    run_in_container(ROOT, ["uv", "run", "build.py", *args])
    try:
        build = configure()
        prepare(build)
        compile_game(build)
        compile_port(build)
        compile_fatfs(build)
        compile_clock(build)
        embed_wad(build)
        link(build)
        finish(build)
    except BuildError as error:
        print(error, file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
