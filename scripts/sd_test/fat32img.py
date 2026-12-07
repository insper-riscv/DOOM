#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: Apache-2.0
# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
"""Cria, sem sudo, uma imagem de cartao FAT32 para os testes FatFs.

O `mkfs.fat` (dosfstools) formata o arquivo esparso; este script grava
os arquivos de teste direto na imagem (cadeias de clusters, diretorio
raiz e a pasta MASTER), sem montar nada, e confere o resultado com
`fsck.fat -n`. As WADs de teste tem conteudo pseudoaleatorio
deterministico (SHAKE-256 do caminho) (`wad_bytes`), entao quem le o
cartao consegue regenerar o esperado.

Uso: uv run --no-project fat32img.py SAIDA.img [--spc 64]
[--size-mib 4096] [--mbr] [--no-map]
"""

import argparse
import hashlib
import os
import struct
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

SECTOR = 512
KIB = 1024
READ_CHUNK = 1 << 20
EOC = 0x0FFFFFFF  # Fim de cadeia de clusters na FAT.
FAT_MEDIA = 0x0FFFFFF8
ROOT_CLUSTER = 2  # O cluster 2 e o diretorio raiz.
FIRST_FREE_CLUSTER = 3
CLUSTER_GAP = 3
ATTR_DIRECTORY = 0x10
ATTR_ARCHIVE = 0x20
FAT_DATE = ((2025 - 1980) << 9) | (1 << 5) | 1
PARTITION_START = 2048
FSINFO_FREE_OFFSET = 488
MBR_PARTITION_OFFSET = 446
MBR_PADDING = 48
MBR_SIGNATURE = b"\x55\xaa"
MBR_PARTITION_TYPE = 0x0C
BOOT_SPC = 13
BOOT_RESERVED = 14
BOOT_NFATS = 16
BOOT_TOTAL = 32
BOOT_FAT_SIZE = 36

# (caminho no cartao, tamanho em bytes, fragmentos). Os tamanhos e os
# nomes imitam o cartao do DOOM em escala menor.
FILES = [
    ("DOOM.WAD", 6 * 1024 * 1024 + 123, 3),
    ("DOOM2.WAD", 3 * 1024 * 1024 + 7, 1),
    ("PLUTONIA.WAD", 1024 * 1024 + 511, 1),
    ("TNT.WAD", 1000 * 1000, 2),
    ("MASTER/VIRGIL.WAD", 150 * 1000 + 3, 1),
    ("MASTER/ATTACK.WAD", 90 * 1000 + 1, 1),
    ("MASTER/TEETH.WAD", 70 * 1000, 1),
    ("MASTER/CANYON.WAD", 33 * 1000 + 5, 1),
]
MAP_TEXT = (
    b"attack.wad: MAP05\r\ncanyon.wad: MAP02\r\n"
    b"teeth.wad: MAP31\r\n           MAP32\r\nvirgil.wad: MAP03\r\n"
)
FILES_MAP = [("MASTER/DOOM2.MAP", MAP_TEXT)]


def wad_bytes(path: str, size: int) -> bytes:
    """Devolve o conteudo de teste da WAD `path`.

    O conteudo tem o cabecalho IWAD/PWAD e bytes pseudoaleatorios fixos.

    Parameters
    ----------
    path : str
        Caminho da WAD no cartao.
    size : int
        Tamanho total em bytes.

    Returns
    -------
    bytes
        Conteudo da WAD, com `size` bytes.
    """
    head = (b"IWAD" if "/" not in path else b"PWAD") + struct.pack(
        "<II", 0, 12
    )
    # O SHAKE-256 e estavel entre versoes do Python.
    return head + hashlib.shake_256(path.encode()).digest(size - len(head))


@dataclass(frozen=True)
class Geometry:
    """Geometria do FAT32 lida do setor de boot."""

    spc: int
    reserved: int
    nfats: int
    fatsz: int
    total: int

    @classmethod
    def from_boot(cls, boot: bytes) -> Geometry:
        """Le a geometria do setor de boot.

        Parameters
        ----------
        boot : bytes
            Setor de boot do volume.

        Returns
        -------
        Geometry
            Geometria do volume.
        """
        return cls(
            spc=boot[BOOT_SPC],
            reserved=struct.unpack_from("<H", boot, BOOT_RESERVED)[0],
            nfats=boot[BOOT_NFATS],
            fatsz=struct.unpack_from("<I", boot, BOOT_FAT_SIZE)[0],
            total=struct.unpack_from("<I", boot, BOOT_TOTAL)[0],
        )

    @property
    def data_start(self) -> int:
        """Primeiro setor da area de dados."""
        return self.reserved + self.nfats * self.fatsz

    @property
    def clusters(self) -> int:
        """Quantidade de clusters da area de dados."""
        return (self.total - self.data_start) // self.spc

    @property
    def cluster_bytes(self) -> int:
        """Tamanho de um cluster em bytes."""
        return self.spc * SECTOR


@dataclass
class Fat32:
    """Escritor minimo de FAT32 sobre um arquivo ja formatado."""

    fd: int
    base: int
    geo: Geometry
    next_free: int = FIRST_FREE_CLUSTER
    fat: dict[int, int] = field(default_factory=lambda: {ROOT_CLUSTER: EOC})

    @classmethod
    def open(cls, path: str, base_sector: int) -> Fat32:
        """Abre a imagem formatada pelo `mkfs.fat`.

        Parameters
        ----------
        path : str
            Caminho do arquivo de imagem.
        base_sector : int
            Setor onde o volume comeca.

        Returns
        -------
        Fat32
            Escritor posicionado no volume.
        """
        fd = os.open(path, os.O_RDWR)
        base = base_sector * SECTOR
        boot = os.pread(fd, SECTOR, base)
        return cls(fd=fd, base=base, geo=Geometry.from_boot(boot))

    @property
    def cluster_bytes(self) -> int:
        """Tamanho de um cluster em bytes."""
        return self.geo.cluster_bytes

    def cluster_offset(self, cluster: int) -> int:
        """Calcula a posicao em bytes do cluster no arquivo.

        Parameters
        ----------
        cluster : int
            Numero do cluster.

        Returns
        -------
        int
            Deslocamento em bytes dentro do arquivo.
        """
        first = self.geo.data_start + (cluster - ROOT_CLUSTER) * self.geo.spc
        return self.base + first * SECTOR

    def alloc(
        self, count: int, fragments: int = 1, gap: int = CLUSTER_GAP
    ) -> list[int]:
        """Reserva `count` clusters em `fragments` pedacos.

        Os pedacos ficam separados por `gap` clusters livres.

        Parameters
        ----------
        count : int
            Quantidade de clusters.
        fragments : int, optional
            Quantidade de pedacos, por padrao 1.
        gap : int, optional
            Clusters livres entre pedacos, por padrao 3.

        Returns
        -------
        list[int]
            Lista dos clusters reservados, na ordem da cadeia.
        """
        clusters: list[int] = []
        per = -(-count // fragments)
        while len(clusters) < count:
            take = min(per, count - len(clusters))
            clusters += range(self.next_free, self.next_free + take)
            self.next_free += take
            if len(clusters) < count:
                self.next_free += gap
        if self.next_free - ROOT_CLUSTER > self.geo.clusters:
            sys.exit("imagem pequena demais para os arquivos")
        for a, b in zip(clusters, [*clusters[1:], EOC], strict=True):
            self.fat[a] = b
        return clusters

    def write_chain(self, clusters: list[int], data: bytes) -> None:
        """Grava `data` nos clusters, na ordem.

        Parameters
        ----------
        clusters : list[int]
            Cadeia de clusters que recebe os dados.
        data : bytes
            Conteudo a gravar.
        """
        size = self.cluster_bytes
        for i, c in enumerate(clusters):
            chunk = data[i * size : (i + 1) * size]
            os.pwrite(self.fd, chunk, self.cluster_offset(c))

    @staticmethod
    def entry(name: str, attr: int, cluster: int, size: int) -> bytes:
        """Monta uma entrada de diretorio 8.3 (sem nomes longos).

        Parameters
        ----------
        name : str
            Nome do arquivo ou pasta, ou "." e "..".
        attr : int
            Atributos da entrada.
        cluster : int
            Primeiro cluster da entrada.
        size : int
            Tamanho em bytes.

        Returns
        -------
        bytes
            A entrada de 32 bytes.
        """
        if name in (".", ".."):
            short = name.ljust(11)
        else:
            base, _, ext = name.partition(".")
            short = base.upper().ljust(8)[:8] + ext.upper().ljust(3)[:3]
        return struct.pack(
            "<11sBBBHHHHHHHI",
            short.encode("ascii"),
            attr,
            0,
            0,
            0,
            FAT_DATE,
            FAT_DATE,
            cluster >> 16,
            0,
            FAT_DATE,
            cluster & 0xFFFF,
            size,
        )

    def flush_fat(self) -> None:
        """Escreve as entradas da FAT em todas as copias."""
        entries = {0: FAT_MEDIA, 1: EOC, **self.fat}
        top = max(entries) + 1
        table = bytearray(top * 4 + (-top * 4 % SECTOR))
        for k, v in entries.items():
            struct.pack_into("<I", table, 4 * k, v)
        geo = self.geo
        for n in range(geo.nfats):
            start = self.base + (geo.reserved + n * geo.fatsz) * SECTOR
            os.pwrite(self.fd, bytes(table), start)


@dataclass(frozen=True)
class ImageSpec:
    """Parametros da imagem a criar."""

    spc: int
    size_mib: int
    mbr: bool = False
    with_map: bool = True


def _mkfs(path: str, spec: ImageSpec, offset: int) -> None:
    """Formata o arquivo esparso com o `mkfs.fat`."""
    subprocess.run(
        [
            "mkfs.fat",
            "-C",
            "-F",
            "32",
            "-s",
            str(spec.spc),
            "-S",
            str(SECTOR),
            *(["--offset", str(offset)] if offset else []),
            path,
            str(spec.size_mib * KIB),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def _make_directories(
    fs: Fat32, contents: list[tuple[str, bytes]]
) -> tuple[dict[str, list[bytes]], dict[str, int]]:
    """Reserva um cluster por pasta e monta as entradas das pastas."""
    dirs: dict[str, list[bytes]] = {"": []}
    for path, _ in contents:
        if "/" in path:
            dirs.setdefault(path.split("/")[0], [])
    dir_cluster: dict[str, int] = {"": ROOT_CLUSTER}
    for d in dirs:
        if d:
            dir_cluster[d] = fs.alloc(1)[0]
            dirs[""].append(Fat32.entry(d, ATTR_DIRECTORY, dir_cluster[d], 0))
            dirs[d] += [
                Fat32.entry(".", ATTR_DIRECTORY, dir_cluster[d], 0),
                Fat32.entry("..", ATTR_DIRECTORY, 0, 0),
            ]
    return dirs, dir_cluster


def _store_files(
    fs: Fat32,
    dirs: dict[str, list[bytes]],
    contents: list[tuple[str, bytes]],
    frags: dict[str, int],
) -> None:
    """Grava cada arquivo numa cadeia de clusters e o lista na pasta."""
    for path, data in contents:
        d, _, name = path.rpartition("/")
        count = -(-len(data) // fs.cluster_bytes)
        clusters = fs.alloc(count, frags.get(path, 1))
        fs.write_chain(clusters, data)
        dirs[d].append(Fat32.entry(name, ATTR_ARCHIVE, clusters[0], len(data)))


def _write_directories(
    fs: Fat32, dirs: dict[str, list[bytes]], dir_cluster: dict[str, int]
) -> None:
    """Grava o conteudo de cada diretorio no seu cluster."""
    for d, entries in dirs.items():
        raw = b"".join(entries)
        if len(raw) > fs.cluster_bytes:
            sys.exit("diretorio maior que um cluster")
        os.pwrite(fs.fd, raw, fs.cluster_offset(dir_cluster[d]))


def _write_fsinfo(fs: Fat32) -> None:
    """Grava no FSInfo os clusters livres e o proximo livre."""
    used = len(fs.fat)  # Clusters ocupados (o da raiz inclusive).
    info = bytearray(os.pread(fs.fd, SECTOR, fs.base + SECTOR))
    struct.pack_into(
        "<II", info, FSINFO_FREE_OFFSET, fs.geo.clusters - used, fs.next_free
    )
    os.pwrite(fs.fd, bytes(info), fs.base + SECTOR)


def _write_mbr(fs: Fat32, offset: int) -> None:
    """Grava um MBR com uma particao FAT32 a partir de `offset`."""
    part = struct.pack(
        "<B3sB3sII",
        0,
        b"\x00\x02\x00",
        MBR_PARTITION_TYPE,
        b"\xfe\xff\xff",
        offset,
        fs.geo.total,
    )
    table = bytes(MBR_PARTITION_OFFSET) + part + bytes(MBR_PADDING)
    os.pwrite(fs.fd, table + MBR_SIGNATURE, 0)


def build(
    path: str, spec: ImageSpec, files: list[tuple[str, int, int]]
) -> None:
    """Formata e popula a imagem.

    Parameters
    ----------
    path : str
        Caminho do arquivo de imagem a criar.
    spec : ImageSpec
        Parametros da imagem (cluster, tamanho, MBR e mapa).
    files : list[tuple[str, int, int]]
        Arquivos de teste: caminho, tamanho e fragmentos.

    Raises
    ------
    subprocess.CalledProcessError
        Se o `mkfs.fat` ou o `fsck.fat` falhar.
    """
    offset = PARTITION_START if spec.mbr else 0
    image = Path(path)
    if image.exists():
        image.unlink()
    _mkfs(path, spec, offset)
    fs = Fat32.open(path, offset)
    contents: list[tuple[str, bytes]] = [
        (p, wad_bytes(p, s)) for p, s, _ in files
    ] + (FILES_MAP if spec.with_map else [])
    dirs, dir_cluster = _make_directories(fs, contents)
    _store_files(fs, dirs, contents, {p: f for p, _, f in files})
    _write_directories(fs, dirs, dir_cluster)
    fs.flush_fat()
    _write_fsinfo(fs)
    if spec.mbr:
        _write_mbr(fs, offset)
    os.close(fs.fd)
    if not spec.mbr:
        subprocess.run(["fsck.fat", "-n", path], check=True)


def _data_extents(fd: int, end: int) -> Iterator[tuple[int, int]]:
    """Percorre as extensoes com dados (inicio e fim) do arquivo."""
    pos = 0
    while pos < end:
        try:
            data = os.lseek(fd, pos, os.SEEK_DATA)
        except OSError:  # Sem dados ate o fim.
            return
        hole = os.lseek(fd, data, os.SEEK_HOLE)
        yield data, hole
        pos = hole


def _read_extent(fd: int, start: int, hole: int) -> dict[int, bytes]:
    """Le os setores nao nulos de uma extensao com dados."""
    sectors: dict[int, bytes] = {}
    at = start
    # O pread pode devolver menos que o pedido: repete ate cobrir tudo.
    while at < hole:
        block = os.pread(fd, min(READ_CHUNK, hole - at), at)
        if not block:
            break
        for i in range(0, len(block), SECTOR):
            chunk = block[i : i + SECTOR].ljust(SECTOR, b"\0")
            if any(chunk):
                sectors[(at + i) // SECTOR] = chunk
        at += len(block)
    return sectors


def load_sectors(path: str) -> dict[int, bytes]:
    """Le os setores nao nulos da imagem.

    Usa os buracos do arquivo esparso para nao ler 4 GiB.

    Parameters
    ----------
    path : str
        Caminho do arquivo de imagem.

    Returns
    -------
    dict[int, bytes]
        Mapa do numero do setor para o seu conteudo.
    """
    sectors: dict[int, bytes] = {}
    fd = os.open(path, os.O_RDONLY)
    end = os.fstat(fd).st_size
    for data, hole in _data_extents(fd, end):
        sectors.update(_read_extent(fd, data, hole))
    os.close(fd)
    return sectors


def main() -> None:
    """Executa a linha de comando."""
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument(
        "--spc", type=int, default=64, help="setores por cluster (64 = 32 KiB)"
    )
    ap.add_argument("--size-mib", type=int, default=4096)
    ap.add_argument(
        "--no-map",
        action="store_true",
        help="sem o MASTER/DOOM2.MAP (vale a tabela embutida no jogo)",
    )
    ap.add_argument(
        "--mbr",
        action="store_true",
        help="particao 1 a partir do setor 2048, com MBR",
    )
    a = ap.parse_args()
    spec = ImageSpec(a.spc, a.size_mib, a.mbr, not a.no_map)
    build(a.out, spec, FILES)


if __name__ == "__main__":
    main()
