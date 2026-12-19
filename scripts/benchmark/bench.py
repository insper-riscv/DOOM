#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: Apache-2.0
# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
"""Benchmark do DOOM na DE0-CV pelo cartão SD.

Roda demos de vários jogos e mede os ciclos por quadro, pela janela de
100 quadros e quadro a quadro. Mexe na placa (reprograma a FPGA e
escreve na SDRAM).

Uso: uv run scripts/benchmark/bench.py

Variáveis obrigatórias:

INSPER_RISCV
    Raiz de um clone do Insper-RISC-V (o riscv-tools usa como --root).
TOOLS
    Clone do Tools (o riscv-tools e o poke.py rodam com
    ``uv run --project $TOOLS``).
SOF
    .sof do SoC DOOM a 100 MHz (a plataforma doom do Insper-RISC-V).
LOAD_FLASH
    load_flash_nohold.py (carrega o doom.bin na janela de instruções da
    SDRAM).
WAD_DIR
    Pasta com as WADs (as mesmas de ``fetch.py --wad-dir``).

Variáveis opcionais:

CABLE
    Cabo JTAG (RISCV_TOOLS_CABLE e o -c do quartus_pgm); padrão o
    primeiro.
WAD_SET
    Jogos do menu (padrão "doom doom2 plutonia tnt master"); precisa
    casar com o cartão.
DEMOS
    Lista "jogo:demo:nome:hud" separada por espaços; jogo é o índice no
    menu (0 Ultimate DOOM, 1 DOOM II, 2 Plutonia, 3 TNT), demo é demo1 a
    demo3, hud é 0 ou force (padrão: as medidas da tabela de
    docs/pt-br/BENCHMARK.md).
STOP
    Quadro em que o jogo encerra (padrão 330).
MAX_WAIT
    Máximo de esperas de 30 s por medida (padrão 16).
SDFS
    raw (padrão) ou fatfs, igual ao cartão que está na placa.
OUT_DIR
    Onde ficam os dumps e o relatório (padrão build-bench/resultado).
"""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
REQUIRED = ("INSPER_RISCV", "TOOLS", "SOF", "LOAD_FLASH", "WAD_DIR")
DEFAULT_WAD_SET = "doom doom2 plutonia tnt master"
DEFAULT_DEMOS = (
    "0:demo1:ultimate_demo1:0 1:demo1:doom2_demo1:0 "
    "1:demo2:doom2_demo2:0 1:demo2:doom2_demo2_hud:force "
    "1:demo3:doom2_demo3:0 2:demo1:plutonia_demo1:0 "
    "3:demo1:tnt_demo1:0"
)
IMAGE_OPT = "-O3 -funroll-loops -flto"
IMAGE_DIR = "build-bench/img"
# Endereços da SDRAM (scripts/layout.sh e scripts/wads.py): a palavra do
# dump-data é o endereço / 4.
WORD_BYTES = 4
MEASURE_ADDR = "0x43780000"
MEASURE_WORD = int(MEASURE_ADDR, 0) // WORD_BYTES
# Ciclos de cada quadro, logo depois dos instantâneos.
FRAME_WORD = MEASURE_WORD + 2048
RESULT_ADDR = "0x43BFF000"
RESULT_WORD = int(RESULT_ADDR, 0) // WORD_BYTES
MEASURE_ZEROS = 3100
RESULT_ZEROS = 16
MEASURE_WORDS = 1040
FRAME_WORDS = 1024
# Magia SERD que o jogo grava no bloco de resultado ao terminar.
RESULT_MAGIC = "53455244;"
WAIT_SECONDS = "30"


class BenchError(Exception):
    """Erro que termina o script com a mensagem no stderr."""


@dataclass(frozen=True)
class Tools:
    """Caminhos e comandos que falam com a placa.

    Attributes
    ----------
    insper : str
        Raiz do clone do Insper-RISC-V.
    tools : str
        Clone do Tools.
    sof : str
        O .sof do SoC DOOM.
    load_flash : str
        O load_flash_nohold.py.
    cable : str
        Cabo JTAG, vazio para o primeiro.
    """

    insper: str
    tools: str
    sof: str
    load_flash: str
    cable: str

    @property
    def riscv_tools(self) -> list[str]:
        """Comando do riscv-tools com a raiz e a configuração."""
        return [
            "uv",
            "run",
            "--project",
            self.tools,
            "riscv-tools",
            "--root",
            self.insper,
            "--config",
            "src/cyclone-v/doom/config.yaml",
        ]

    @property
    def python(self) -> list[str]:
        """Comando do Python do ambiente do Tools."""
        return ["uv", "run", "--project", self.tools, "python"]


@dataclass(frozen=True)
class Demo:
    """Uma medida da lista DEMOS.

    Attributes
    ----------
    game : str
        Índice do jogo no menu.
    demo : str
        Nome da demo, de demo1 a demo3.
    name : str
        Nome da medida, usado nos arquivos de saída.
    hud : str
        0 ou force.
    """

    game: str
    demo: str
    name: str
    hud: str


@dataclass(frozen=True)
class Plan:
    """Parâmetros de cada medida.

    Attributes
    ----------
    wad_dir : str
        Pasta das WADs.
    wad_set : str
        Jogos do menu.
    stop : str
        Quadro em que o jogo encerra.
    max_wait : int
        Máximo de esperas de 30 s por medida.
    sdfs : str
        raw ou fatfs.
    out_dir : str
        Pasta dos dumps e do relatório.
    """

    wad_dir: str
    wad_set: str
    stop: str
    max_wait: int
    sdfs: str
    out_dir: str


def call(
    command: list[str],
    cwd: str | None = None,
    quiet: bool = False,
) -> None:
    """Executa um comando e sai com o código dele se falhar.

    Parameters
    ----------
    command : list[str]
        Comando e argumentos.
    cwd : str | None, optional
        Pasta de trabalho, por padrão a atual.
    quiet : bool, optional
        Se descarta o stdout, por padrão False.

    Raises
    ------
    SystemExit
        Se o comando terminar com código diferente de zero.
    """
    sys.stdout.flush()
    out = subprocess.DEVNULL if quiet else None
    code = subprocess.run(command, cwd=cwd, stdout=out, check=False).returncode
    if code != 0:
        raise SystemExit(code)


def program_fpga(tools: Tools) -> None:
    """Programa a FPGA com o .sof do SoC DOOM.

    Parameters
    ----------
    tools : Tools
        Caminhos e comandos da placa.
    """
    call(
        [
            "quartus_pgm",
            "-c",
            tools.cable or "1",
            "-m",
            "jtag",
            "-o",
            f"p;{tools.sof}",
        ],
        quiet=True,
    )


def parse_demo(cfg: str) -> Demo:
    """Separa uma entrada "jogo:demo:nome:hud" de DEMOS.

    Parameters
    ----------
    cfg : str
        A entrada.

    Returns
    -------
    Demo
        A medida descrita.
    """
    game, _, rest = cfg.partition(":")
    demo, _, rest = rest.partition(":")
    name, _, hud = rest.partition(":")
    return Demo(game, demo, name, hud)


def build_image(plan: Plan, demo: Demo) -> None:
    """Compila a imagem de medição de uma demo.

    Sem menu manual, o jogo escolhido roda a demo até o quadro STOP e
    para.

    Parameters
    ----------
    plan : Plan
        Parâmetros da medida.
    demo : Demo
        A medida.
    """
    env = {
        **os.environ,
        "OUT": IMAGE_DIR,
        "TARGET": "board",
        "OPT": IMAGE_OPT,
        "HUD": demo.hud,
        "SDFS": plan.sdfs,
        "WAD_DIR": plan.wad_dir,
        "WAD_SET": plan.wad_set,
        "PLATFORM_DIR": "platform_doom",
        "MENU": "1",
        "MENU_AUTO": "1",
        "MENU_AUTO_GAME": demo.game,
        "MENU_AUTO_DEMO": demo.demo,
        "MEASURE": "1",
        "MEASURE_STOP": plan.stop,
        "VIDEO": "1",
        "INTERACTIVE": "1",
        "SD": "demand",
        "ONDEMAND": "1",
    }
    log = Path(plan.out_dir, f"{demo.name}.build.log")
    with log.open("wb") as handle:
        code = subprocess.run(
            ["uv", "run", "build.py"],
            env=env,
            stdout=handle,
            stderr=subprocess.STDOUT,
            check=False,
        ).returncode
    if code != 0:
        raise SystemExit(code)


def zero_blocks(tools: Tools) -> None:
    """Zera os blocos de medição e de resultado da SDRAM.

    A SDRAM guarda a execução anterior, então os blocos são zerados
    antes de gravar a imagem.

    Parameters
    ----------
    tools : Tools
        Caminhos e comandos da placa.
    """
    poke = str(ROOT / "scripts" / "benchmark" / "poke.py")
    for addr, count in (
        (MEASURE_ADDR, MEASURE_ZEROS),
        (RESULT_ADDR, RESULT_ZEROS),
    ):
        call(
            [*tools.python, poke, addr, *(["0"] * count)],
            cwd=tools.insper,
            quiet=True,
        )


def flash_image(tools: Tools) -> None:
    """Grava o doom.bin na janela de instruções e mostra a última linha.

    Parameters
    ----------
    tools : Tools
        Caminhos e comandos da placa.

    Raises
    ------
    SystemExit
        Se o carregador falhar.
    """
    image = ROOT / IMAGE_DIR / "doom.bin"
    result = subprocess.run(
        [*tools.python, tools.load_flash, str(image)],
        cwd=tools.insper,
        stdout=subprocess.PIPE,
        text=True,
        check=False,
    )
    lines = result.stdout.splitlines()
    if lines:
        print(lines[-1], flush=True)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def wait_result(tools: Tools, plan: Plan, name: str) -> None:
    """Espera o bloco de resultado ganhar a magia SERD.

    O jogo chegou ao quadro STOP quando a magia aparece.

    Parameters
    ----------
    tools : Tools
        Caminhos e comandos da placa.
    plan : Plan
        Parâmetros da medida.
    name : str
        Nome da medida.
    """
    res = Path(plan.out_dir, f"{name}.res.mif")
    for _ in range(plan.max_wait):
        call(["sleep", WAIT_SECONDS])
        call(
            [
                *tools.riscv_tools,
                "dump-data",
                str(res),
                "--start-word",
                str(RESULT_WORD),
                "--words",
                str(RESULT_ZEROS),
            ],
            quiet=True,
        )
        if res.is_file() and RESULT_MAGIC in res.read_text(
            encoding="utf-8", errors="replace"
        ):
            break


def report(tools: Tools, plan: Plan, name: str) -> None:
    """Tira os dumps da placa e gera o relatório da medida.

    Parameters
    ----------
    tools : Tools
        Caminhos e comandos da placa.
    plan : Plan
        Parâmetros da medida.
    name : str
        Nome da medida.
    """
    base = f"{plan.out_dir}/{name}"
    for kind, word, words in (
        ("meas", MEASURE_WORD, MEASURE_WORDS),
        ("frm", FRAME_WORD, FRAME_WORDS),
    ):
        call(
            [
                *tools.riscv_tools,
                "dump-data",
                f"{base}.{kind}.mif",
                "--start-word",
                str(word),
                "--words",
                str(words),
            ],
            quiet=True,
        )
    sys.stdout.flush()
    result = subprocess.run(
        [
            *tools.python,
            "-I",
            "scripts/benchmark/analyze.py",
            f"{base}.meas.mif",
            f"{base}.frm.mif",
            f"{base}.res.mif",
        ],
        stdout=subprocess.PIPE,
        text=True,
        check=False,
    )
    sys.stdout.write(result.stdout)
    sys.stdout.flush()
    Path(f"{base}.txt").write_text(result.stdout, encoding="utf-8")
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def measure_demo(tools: Tools, plan: Plan, cfg: str) -> None:
    """Mede uma demo: compila, grava, espera e gera o relatório.

    Parameters
    ----------
    tools : Tools
        Caminhos e comandos da placa.
    plan : Plan
        Parâmetros da medida.
    cfg : str
        Entrada "jogo:demo:nome:hud" de DEMOS.
    """
    demo = parse_demo(cfg)
    print(f"=== {demo.name}", flush=True)
    shutil.rmtree(IMAGE_DIR, ignore_errors=True)
    build_image(plan, demo)
    zero_blocks(tools)
    program_fpga(tools)
    flash_image(tools)
    program_fpga(tools)
    wait_result(tools, plan, demo.name)
    report(tools, plan, demo.name)


def load_settings() -> tuple[Tools, Plan, list[str]]:
    """Lê as variáveis de ambiente do benchmark.

    Returns
    -------
    tuple[Tools, Plan, list[str]]
        Os comandos da placa, os parâmetros e as demos.

    Raises
    ------
    BenchError
        Se faltar uma variável obrigatória.
    """
    for name in REQUIRED:
        if not os.environ.get(name):
            raise BenchError(f"defina {name}")
    get = os.environ.get
    tools = Tools(
        os.environ["INSPER_RISCV"],
        os.environ["TOOLS"],
        os.environ["SOF"],
        os.environ["LOAD_FLASH"],
        get("CABLE") or "",
    )
    plan = Plan(
        os.environ["WAD_DIR"],
        get("WAD_SET") or DEFAULT_WAD_SET,
        get("STOP") or "330",
        int(get("MAX_WAIT") or "16"),
        get("SDFS") or "raw",
        get("OUT_DIR") or "build-bench/resultado",
    )
    return tools, plan, (get("DEMOS") or DEFAULT_DEMOS).split()


def main() -> int:
    """Roda todas as medidas.

    Returns
    -------
    int
        Código de saída do programa.
    """
    os.chdir(ROOT)
    try:
        tools, plan, demos = load_settings()
    except BenchError as error:
        print(error, file=sys.stderr, flush=True)
        return 1
    if tools.cable:
        os.environ["RISCV_TOOLS_CABLE"] = tools.cable
    Path(plan.out_dir).mkdir(parents=True, exist_ok=True)
    for cfg in demos:
        measure_demo(tools, plan, cfg)
    print(f"Relatorios em {plan.out_dir}/*.txt", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
