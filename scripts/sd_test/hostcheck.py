#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: Apache-2.0
# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
"""Confere uma imagem FAT32 de teste com o FatFs no host.

Usa o doom_fatfs.c e o FatFs compilados no host (sem simulador): monta,
lista e le.
"""

import ctypes
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
WAD_TABLE_BYTES = 32 * 16  # 32 entradas de nome, endereco e tamanho.
READ_SLACK = 8  # Folga do buffer de leitura, em bytes.
MIB2 = 2 * 1024 * 1024
SOURCES = (
    ("stub", "scripts/sd_test/host_stub.c", ["-Wall"]),
    ("fatfs", "port/doom_fatfs.c", ["-Wall", "-Wextra", "-Werror"]),
    ("diskio", "port/doom_diskio.c", ["-Wall", "-Wextra", "-Werror"]),
    ("ff", "fatfs/source/ff.c", ["-w"]),
)
MASTER_WADS = ("ATTACK.WAD", "CANYON.WAD", "TEETH.WAD", "VIRGIL.WAD")


def load_fat32img() -> ModuleType:
    """Carrega o modulo fat32img que gera o conteudo esperado.

    Returns
    -------
    ModuleType
        O modulo `scripts/sd_test/fat32img.py` carregado.

    Raises
    ------
    ImportError
        Se o modulo nao puder ser carregado.
    """
    spec = importlib.util.spec_from_file_location(
        "fat32img", ROOT / "scripts/sd_test/fat32img.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError("nao foi possivel carregar fat32img.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def compile_library(tmp: Path) -> ctypes.CDLL:
    """Compila as fontes do jogo e do FatFs numa biblioteca do host.

    Parameters
    ----------
    tmp : Path
        Pasta temporaria dos objetos e da biblioteca.

    Returns
    -------
    ctypes.CDLL
        A biblioteca compartilhada carregada.
    """
    objs: list[str] = []
    for name, src, flags in SOURCES:
        obj = tmp / f"{name}.o"
        subprocess.run(
            [
                "gcc",
                "-c",
                "-fPIC",
                "-O1",
                *flags,
                "-DDOOM_SD_DEMAND",
                "-DDOOM_SD_FATFS",
                f"-I{ROOT / 'port'}",
                f"-I{ROOT / 'fatfs/source'}",
                f"-I{ROOT / 'scripts/sd_test'}",
                "-o",
                str(obj),
                str(ROOT / src),
            ],
            check=True,
        )
        objs.append(str(obj))
    subprocess.run(
        ["gcc", "-shared", "-o", str(tmp / "l.so"), *objs], check=True
    )
    return ctypes.CDLL(str(tmp / "l.so"))


def read_cases(size: int) -> tuple[tuple[int, int], ...]:
    """Lista os pares (deslocamento, tamanho) lidos de uma WAD.

    Parameters
    ----------
    size : int
        Tamanho da WAD em bytes.

    Returns
    -------
    tuple[tuple[int, int], ...]
        Pares de deslocamento e tamanho da leitura.
    """
    return (
        (0, 12),
        (size // 2 + 3, 700),
        (size - 300, 300),
        (5, 40),
        (size - 10, 100),
        (MIB2 + 100, 1000),
    )


def check_read(
    lib: ctypes.CDLL,
    handle: int,
    path: str,
    want: bytes,
    case: tuple[int, int],
) -> bool:
    """Le um trecho da WAD pelo FatFs e compara com o esperado.

    Parameters
    ----------
    lib : ctypes.CDLL
        Biblioteca do host.
    handle : int
        Indice da WAD.
    path : str
        Caminho da WAD no cartao.
    want : bytes
        Conteudo esperado da WAD inteira.
    case : tuple[int, int]
        Deslocamento e tamanho da leitura.

    Returns
    -------
    bool
        True se a leitura bate com o esperado.
    """
    off, ln = case
    buf = (ctypes.c_uint8 * (ln + READ_SLACK))()
    lib.doom_wad_read.restype = ctypes.c_size_t
    got = lib.doom_wad_read(
        ctypes.c_uint32(handle),
        ctypes.c_uint32(off),
        buf,
        ctypes.c_size_t(ln),
    )
    exp = want[off : off + ln]
    if got == len(exp) and bytes(buf)[:got] == exp:
        return True
    first = next(
        (i for i in range(min(got, len(exp))) if buf[i] != exp[i]),
        None,
    )
    print(
        "ERRO",
        path,
        off,
        ln,
        "got",
        got,
        "esperado",
        len(exp),
        "primeiro byte diferente",
        first,
    )
    return False


def main() -> None:
    """Monta a imagem do argumento e confere a leitura de cada WAD."""
    fat32img = load_fat32img()
    lib = compile_library(Path(tempfile.mkdtemp()))
    lib.host_open(sys.argv[1].encode())
    print("load_index", lib.doom_sd_load_index())
    # Confere que os simbolos da tabela de WADs existem na biblioteca.
    (ctypes.c_uint8 * WAD_TABLE_BYTES).in_dll(lib, "doom_dyn_wad_table")
    ctypes.c_int.in_dll(lib, "doom_dyn")
    paths = ["DOOM.WAD", "DOOM2.WAD", "PLUTONIA.WAD", "TNT.WAD"] + [
        "MASTER/" + x for x in MASTER_WADS
    ]
    bad = 0
    for handle, path in enumerate(paths):
        size = next(s for q, s, _ in fat32img.FILES if q == path)
        want = fat32img.wad_bytes(path, size)
        for case in read_cases(len(want)):
            if not check_read(lib, handle, path, want, case):
                bad += 1
    print("ok" if not bad else f"{bad} erros")


if __name__ == "__main__":
    main()
