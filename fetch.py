#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: Apache-2.0
# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
"""Baixa as dependências de terceiros da porta do DOOM.

Baixa a doomgeneric (commit fixado) em doomgeneric/, o FatFs R0.15a
(SHA-256 fixado, forma sdcard_FatFs) em fatfs/, o runtime da plataforma
doom (commit fixado do Insper-RISC-V) em Insper-RISC-V/ e, se você não
indicar as suas WADs, a doom1.wad shareware v1.9 em doom1.wad,
conferindo o SHA-256 e o SHA-1 da WAD. Precisa de git e curl no
host.

Uso: uv run fetch.py [--wad-dir PASTA]
"""

import fnmatch
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

# Commit da doomgeneric (GPL-2.0) usado na porta.
DG_COMMIT = "e257a09527062bfb986b6e5e0780839b6cbd5b71"
DG_URL = "https://github.com/ozkl/doomgeneric.git"
# Patches de velocidade, aplicados em ordem sobre a doomgeneric. A
# terceira rodada (menos instruções por quadro, imagem idêntica) tem um
# patch por assunto, patches/doomgeneric-speed3-*.patch, aplicados em
# ordem alfabética depois destes.
DG_PATCHES = (
    "../patches/doomgeneric-speed.patch",
    "../patches/doomgeneric-speed2.patch",
)

# SHA-256 e SHA-1 da doom1.wad shareware v1.9, 4196020 bytes.
WAD_SHA256 = "1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771"
WAD_SHA1 = "5b2e249b9c5133ec987b3ea77596381dc0d6bc1d"
WAD_URL = (
    "https://raw.githubusercontent.com/Doom-Utils/shareware-collection/"
    "master/Doom%201.9/doom1.wad"
)

# Runtime da plataforma doom (Apache-2.0) do Insper-RISC-V, em commit
# fixado: só a pasta src/cyclone-v/doom/runtime.
IR_COMMIT = "20e71cca6d3e25d7bbee49ace0a751dbf7ec3cd0"
IR_URL = "https://github.com/insper-riscv/Insper-RISC-V.git"
IR_RUNTIME = "/src/cyclone-v/doom/runtime"

# FatFs R0.15a (ChaN, licença permissiva de uma cláusula).
FATFS_URL = "https://elm-chan.org/fsw/ff/arc/ff15a.zip"
FATFS_SHA256 = (
    "74737b1cafa1a67a3f722dd0d1a44767c5b54d37b6300ad3825a904cbe88fc3c"
)
FATFS_EXCLUDES = ("source/ffconf.h", "documents/*")

# SHA-256 de referência das WADs v1.9 da cópia DOS do pacote DOOM e
# DOOM II. Uma WAD de outra edicao avisa, mas segue.
WAD_REFS = {
    "doom.wad": (
        "6fdf361847b46228cfebd9f3af09cd844282ac75f3edbb61ca4cb27103ce2e7f"
    ),
    "doom2.wad": (
        "10d67824b11025ddd9198e8cfc87ca335ee6e2d3e63af4180fa9b8a471893255"
    ),
    "plutonia.wad": (
        "a83b00c636fa3308286e76b1b3153fc14507caf994b0450770421260b08efed8"
    ),
    "tnt.wad": (
        "c0a9c29d023af2737953663d0e03177d9b7b7b64146c158dcc2a07f9ec18f353"
    ),
}

# Profundidade máxima da busca de WADs sob a pasta indicada.
MAX_DEPTH = 4
# Código de saída de erro de uso na linha de comando.
EXIT_USAGE = 2

HELP = """\
SPDX-License-Identifier: Apache-2.0
Baixa a doomgeneric (commit fixado) em doomgeneric/, o FatFs R0.15a \
(SHA-256 fixado, forma sdcard_FatFs) em fatfs/, o runtime da plataforma doom
(commit fixado do Insper-RISC-V) em Insper-RISC-V/ e, se voce nao indicar \
as suas WADs, a doom1.wad
shareware v1.9 em doom1.wad, conferindo o SHA-256 e o SHA-1 da WAD.
Precisa de git e curl no host.

Uso: uv run fetch.py [--wad-dir PASTA]
  --wad-dir PASTA  usa as WADs que estao em PASTA (doom.wad, doom2.wad, \
plutonia.wad, tnt.wad e a pasta do Master
                   Levels, em qualquer nivel ate 4 abaixo, sem \
diferenciar maiusculas de minusculas) no lugar da
                   shareware: nao baixa a doom1.wad, guarda a pasta em \
.wad-dir e lista as WADs achadas. O
                   build com MENU=1 (build.py) le essa pasta."""


def say(text: str) -> None:
    """Escreve uma linha no stdout, já descarregada.

    Parameters
    ----------
    text : str
        Texto da linha.
    """
    print(text, flush=True)


def fail(text: str, code: int = 1) -> int:
    """Escreve uma mensagem no stderr e devolve o código de saída.

    Parameters
    ----------
    text : str
        Mensagem de erro.
    code : int, optional
        Código de saída devolvido, por padrão 1.

    Returns
    -------
    int
        O código de saída.
    """
    print(text, file=sys.stderr, flush=True)
    return code


def run(*cmd: str) -> None:
    """Executa um comando e sai com o código dele se falhar.

    Parameters
    ----------
    *cmd : str
        Comando e argumentos.

    Raises
    ------
    SystemExit
        Se o comando terminar com código diferente de zero.
    """
    code = subprocess.run(cmd, check=False).returncode
    if code != 0:
        raise SystemExit(code)


def file_hash(path: Path, algorithm: str) -> str:
    """Calcula o hash de um arquivo.

    Parameters
    ----------
    path : Path
        Arquivo a ler.
    algorithm : str
        Nome do algoritmo do hashlib.

    Returns
    -------
    str
        Hash em hexadecimal.
    """
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, algorithm).hexdigest()


def check_hash(path: Path, algorithm: str, expected: str) -> None:
    """Confere o hash de um arquivo, como `sha256sum -c`.

    Parameters
    ----------
    path : Path
        Arquivo a conferir.
    algorithm : str
        Nome do algoritmo do hashlib.
    expected : str
        Hash esperado.

    Raises
    ------
    SystemExit
        Se o hash calculado for diferente do esperado.
    """
    if file_hash(path, algorithm) == expected:
        say(f"{path}: OK")
        return
    say(f"{path}: FAILED")
    tool = f"{algorithm}sum"
    fail(f"{tool}: WARNING: 1 computed checksum did NOT match")
    raise SystemExit(1)


def find_files(root: Path, matches: str) -> list[Path]:
    """Lista os arquivos sob uma pasta, como `find -L -maxdepth 4`.

    Parameters
    ----------
    root : Path
        Pasta de onde partir a busca.
    matches : str
        Texto que o nome do arquivo tem de ter no final, sem diferenciar
        maiúsculas de minúsculas.

    Returns
    -------
    list[Path]
        Caminhos achados, em ordem.
    """
    found: list[str] = []
    for here, dirs, names in os.walk(root, followlinks=True):
        depth = len(Path(here).relative_to(root).parts)
        if depth + 1 >= MAX_DEPTH:
            dirs.clear()
        found.extend(
            str(Path(here, name))
            for name in names
            if name.casefold().endswith(matches) and Path(here, name).is_file()
        )
    return [Path(item) for item in sorted(found)]


def parse_args(args: list[str]) -> tuple[str, int | None]:
    """Lê os argumentos da linha de comando.

    Parameters
    ----------
    args : list[str]
        Argumentos, sem o nome do programa.

    Returns
    -------
    tuple[str, int | None]
        A pasta pedida em --wad-dir (vazia se não houver) e o código de
        saída se o programa deve terminar já, ou None.
    """
    wad_dir = ""
    rest = list(args)
    while rest:
        arg = rest.pop(0)
        if arg == "--wad-dir":
            if not rest:
                return "", fail("--wad-dir pede a pasta das WADs", EXIT_USAGE)
            wad_dir = rest.pop(0)
        elif arg.startswith("--wad-dir="):
            wad_dir = arg.removeprefix("--wad-dir=")
        elif arg in {"-h", "--help"}:
            say(HELP)
            return "", 0
        else:
            msg = f"argumento desconhecido: {arg} (use --wad-dir PASTA)"
            return "", fail(msg, EXIT_USAGE)
    return wad_dir, None


def speed3_patches() -> list[str]:
    """Lista os patches da terceira rodada, em ordem alfabética.

    Returns
    -------
    list[str]
        Os caminhos relativos à pasta doomgeneric/, vazia sem patches.
    """
    found = sorted(Path("patches").glob("doomgeneric-speed3-*.patch"))
    return [f"../{patch.as_posix()}" for patch in found]


def fetch_doomgeneric() -> None:
    """Baixa a doomgeneric no commit fixado e aplica os patches."""
    if not Path("doomgeneric/.git").is_dir():
        run("git", "clone", "-q", DG_URL, "doomgeneric")
    run("git", "-C", "doomgeneric", "checkout", "-q", "-f", DG_COMMIT)
    for patch in (*DG_PATCHES, *speed3_patches()):
        run("git", "-C", "doomgeneric", "apply", patch)


def fetch_runtime() -> None:
    """Baixa só o runtime da plataforma doom do Insper-RISC-V."""
    if not Path("Insper-RISC-V/.git").is_dir():
        run(
            "git",
            "clone",
            "-q",
            "--filter=blob:none",
            "--no-checkout",
            IR_URL,
            "Insper-RISC-V",
        )
    run(
        "git",
        "-C",
        "Insper-RISC-V",
        "sparse-checkout",
        "set",
        "--no-cone",
        IR_RUNTIME,
    )
    run("git", "-C", "Insper-RISC-V", "checkout", "-q", IR_COMMIT)


def fetch_fatfs() -> int:
    """Baixa o FatFs, sem o ffconf.h, que o build pega da porta.

    Returns
    -------
    int
        Código de saída: 0 se o FatFs está em fatfs/.
    """
    if Path("fatfs/source/ff.c").is_file():
        return 0
    shutil.rmtree("fatfs", ignore_errors=True)
    Path("fatfs.zip").unlink(missing_ok=True)
    run("curl", "-fsSL", "-o", "fatfs.zip", FATFS_URL)
    check_hash(Path("fatfs.zip"), "sha256", FATFS_SHA256)
    Path("fatfs").mkdir()
    with zipfile.ZipFile("fatfs.zip") as archive:
        for name in archive.namelist():
            if not any(fnmatch.fnmatch(name, g) for g in FATFS_EXCLUDES):
                archive.extract(name, "fatfs")
    Path("fatfs.zip").unlink(missing_ok=True)
    return 0


def describe_wad(name: str, path: Path) -> None:
    """Confere uma WAD do usuário contra a referência e a descreve.

    Parameters
    ----------
    name : str
        Nome do arquivo de referência, como doom.wad.
    path : Path
        Caminho da WAD achada.
    """
    got = file_hash(path, "sha256")
    if got == WAD_REFS[name]:
        say(
            f"  {name}: {path} "
            "(SHA-256 confere com a referencia da copia DOS v1.9)"
        )
        return
    say(
        f"  {name}: {path} (SHA-256 {got} difere da referencia da "
        "copia DOS v1.9: confira a edicao; o gabarito do timedemo "
        "pode mudar)"
    )


def use_user_wads(wad_arg: str) -> int:
    """Registra a pasta de WADs do usuário e lista o que há nela.

    Parameters
    ----------
    wad_arg : str
        Pasta indicada em --wad-dir.

    Returns
    -------
    int
        Código de saída: 0 se achou alguma WAD, 1 caso contrário.
    """
    if not Path(wad_arg).is_dir():
        return fail(f"{wad_arg} nao e uma pasta")
    root = Path(os.path.normpath(Path.cwd() / wad_arg))
    Path(".wad-dir").write_text(f"{root}\n", encoding="utf-8")
    say(f"WADs em {root} (a doom1.wad shareware nao foi baixada):")
    found = 0
    for name in WAD_REFS:
        hits = [p for p in find_files(root, name) if p.name.casefold() == name]
        if hits:
            found += 1
            describe_wad(name, hits[0])
    masters = [
        p for p in find_files(root, ".wad") if "master" in str(p).casefold()
    ]
    say(f"  Master Levels: {len(masters)} WADs")
    if found == 0:
        return fail(
            "nenhuma das WADs doom.wad, doom2.wad, plutonia.wad ou "
            f"tnt.wad esta em {root}"
        )
    return 0


def fetch_shareware() -> None:
    """Baixa a doom1.wad shareware e confere os hashes dela."""
    Path(".wad-dir").unlink(missing_ok=True)
    wad = Path("doom1.wad")
    if not wad.is_file():
        run("curl", "-fsSL", "-o", "doom1.wad", WAD_URL)
    check_hash(wad, "sha256", WAD_SHA256)
    check_hash(wad, "sha1", WAD_SHA1)


def main(args: list[str]) -> int:
    """Executa o fetch inteiro.

    Parameters
    ----------
    args : list[str]
        Argumentos da linha de comando, sem o nome do programa.

    Returns
    -------
    int
        Código de saída do programa.
    """
    os.chdir(Path(__file__).resolve().parent)
    wad_arg, code = parse_args(args)
    if code is not None:
        return code
    fetch_doomgeneric()
    fetch_runtime()
    code = fetch_fatfs()
    if code != 0:
        return code
    if wad_arg:
        return use_user_wads(wad_arg)
    fetch_shareware()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
