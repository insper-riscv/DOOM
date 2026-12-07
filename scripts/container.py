"""Reexecuta um comando dentro do container dev_tools.

Módulo importado pelo build.py; o scripts/container.sh faz o mesmo para
os scripts em Bash. A função ``run_in_container`` reexecuta o comando
dentro do container dev_tools, a menos que ele já rode lá
(DOOM_IN_CONTAINER=1).

Variáveis: DEV_TOOLS_IMAGE (imagem do container), WAD_DIR e as demais
variáveis do build, repassadas ao container quando definidas.
"""

import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

DEFAULT_IMAGE = "ghcr.io/insper-riscv/dev_tools:latest"
# Pasta do projeto dentro do container e HOME das ferramentas.
MOUNT = "/w"
CONTAINER_HOME = "/w/.home"
# Variáveis repassadas ao container, na ordem do `docker run`.
PASSED_VARS = (
    "WAD_DIR",
    "WAD_SET",
    "MENU",
    "MENU_SCRIPT",
    "MENU_STOP",
    "DOOM_IN_CONTAINER=1",
    "OPT",
    "OUT",
    "RAM_ORIGIN",
    "RAM_LENGTH",
    "TARGET",
    "PLATFORM_DIR",
    "MEASURE",
    "MEASURE_STOP",
    "MENU_AUTO",
    "MENU_AUTO_GAME",
    "MENU_AUTO_DEMO",
    "VIDEO",
    "INTERACTIVE",
    "HUD",
    "SD",
    "SDFS",
    "ONDEMAND",
    "TESTKEYS",
    "IDLE_MS",
    "PROFILE",
    "FB_SCRATCH",
    "MODE",
    "VSYNC",
    "VCRC_FRAMES",
    "EXPECTED_CRC32",
)


def in_container() -> bool:
    """Diz se o programa já roda dentro do container.

    Returns
    -------
    bool
        True se DOOM_IN_CONTAINER vale 1.
    """
    return (os.environ.get("DOOM_IN_CONTAINER") or "0") == "1"


def wad_mount(root: Path) -> list[str]:
    """Monta, só para leitura, a pasta das WADs do usuário.

    As WADs do usuário (fetch.py --wad-dir) ficam fora da pasta do
    projeto. Quando a pasta existe, também exporta WAD_DIR para o
    container.

    Parameters
    ----------
    root : Path
        Pasta do projeto, onde fica o .wad-dir.

    Returns
    -------
    list[str]
        Os argumentos `-v` do docker, ou vazio sem pasta de WADs.
    """
    wad_dir = os.environ.get("WAD_DIR", "")
    marker = root / ".wad-dir"
    if not wad_dir and marker.is_file():
        wad_dir = marker.read_text(encoding="utf-8").rstrip("\n")
    if wad_dir and Path(wad_dir).is_dir():
        os.environ["WAD_DIR"] = wad_dir
        return ["-v", f"{wad_dir}:{wad_dir}:ro"]
    return []


def docker_command(root: Path, command: Sequence[str]) -> list[str]:
    """Monta a linha de comando do `docker run`.

    Parameters
    ----------
    root : Path
        Pasta do projeto, montada em /w.
    command : Sequence[str]
        Comando a executar dentro do container.

    Returns
    -------
    list[str]
        O comando completo, com o docker na frente.
    """
    image = os.environ.get("DEV_TOOLS_IMAGE") or DEFAULT_IMAGE
    passed = [part for name in PASSED_VARS for part in ("-e", name)]
    return [
        "docker",
        "run",
        "--rm",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "-e",
        f"HOME={CONTAINER_HOME}",
        *wad_mount(root),
        *passed,
        "-v",
        f"{root}:{MOUNT}",
        "-w",
        MOUNT,
        image,
        *command,
    ]


def run_in_container(root: Path, command: Sequence[str]) -> None:
    """Reexecuta o comando no container dev_tools e termina.

    Não faz nada se o programa já roda no container.

    Parameters
    ----------
    root : Path
        Pasta do projeto, montada em /w.
    command : Sequence[str]
        Comando a executar dentro do container.

    Raises
    ------
    SystemExit
        Com o código do container, ou 1 se não houver docker.
    """
    if in_container():
        return
    if shutil.which("docker") is None:
        print(
            "docker indisponivel: rode no container dev_tools com "
            "DOOM_IN_CONTAINER=1",
            file=sys.stderr,
            flush=True,
        )
        raise SystemExit(1)
    result = subprocess.run(docker_command(root, command), check=False)
    raise SystemExit(result.returncode)
