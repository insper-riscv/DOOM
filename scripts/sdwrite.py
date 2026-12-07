#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: Apache-2.0
# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
"""Grava o wads.bin e o cabecalho do DOOM num cartao microSD.

A gravacao e crua, sem sistema de arquivos, e tambem pode ir para um
arquivo de imagem. O texto completo do formato, do uso e das travas de
seguranca fica em `DESCRIPTION`, que e a ajuda mostrada por `--help`.
"""

import argparse
import json
import os
import stat
import struct
import subprocess
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, Required, TypedDict, cast

DESCRIPTION = "\n".join(
    (
        "Grava o wads.bin e o cabecalho do DOOM num cartao microSD (cru, "
        "sem sistema de arquivos) ou num arquivo de imagem.",
        "",
        "Formato (port/doom_sd.h): setor H (padrao 2048) com o cabecalho "
        "de 512 bytes, depois o indice (128 bytes por WAD)",
        "e, a partir de um setor multiplo de 8, o payload, que e o "
        "wads.bin sem mudar um byte.",
        "",
        "Uso (so biblioteca padrao; Python sempre por uv):",
        "",
        "    uv run --no-project scripts/sdwrite.py --dry-run "
        "--target /dev/mmcblk0",
        "    uv run --no-project scripts/sdwrite.py --target /dev/mmcblk0 "
        "--destroy-existing --confirm /dev/mmcblk0",
        "    uv run --no-project scripts/sdwrite.py --target sd.img"
        "            # arquivo de imagem, sem travas de disco",
        "",
        "Travas para dispositivo de bloco: o usuario nomeia o dispositivo "
        "na linha de comando (nada e adivinhado), tem de ser",
        "um disco inteiro (nao particao) de cartao SD/MMC ou removivel, "
        "nao pode ter nenhuma particao montada nem ser usado",
        "como swap, tem de caber o payload, e o nome e confirmado "
        "(digitado, ou --confirm com o mesmo nome). Se a regiao a gravar",
        "cruza uma particao existente (um FAT32 recem formatado, por "
        "exemplo), recusa, a menos que --destroy-existing, que",
        "tambem zera o setor 0 (tabela de particoes) para o cartao nao "
        "ficar com uma tabela que aponta para um FAT quebrado.",
        "",
    )
)

SECTOR = 512
MAGIC0 = 0x4D4F4F44  # 'DOOM'
MAGIC1 = 0x31304453  # 'SD01'
VERSION = 1
FLAG_PAYLOAD = 1
ENTRY_BYTES = 128
MAX_WADS = 32
CHUNK = 1 << 20
MIB_SHIFT = 20
MAX_DISK_BYTES = 512 * 1024**3
HEADER_BYTES = 508  # O cabecalho tem 512 bytes, o ultimo campo e o CRC.
ENTRIES_PER_SECTOR = 4
PAYLOAD_ALIGN_SECTORS = 8
WAD_ALIGN_BYTES = 4096
NAME_BYTES = 16
TITLE_BYTES = 32
SUBTITLE_BYTES = 48
DEFAULT_HEADER_SECTOR = 2048
DEFAULT_DEST_ADDR = 0x40100000
FILE_MODE = 0o644
EXIT_REFUSED = 2
TRUE_TEXTS = ("1", "True", "true")

TITLES = {
    "doom.wad": ("ULTIMATE DOOM", "4 EPISODES - 36 LEVELS"),
    "doom2.wad": ("DOOM II", "HELL ON EARTH - 32 LEVELS"),
    "plutonia.wad": ("PLUTONIA", "THE PLUTONIA EXPERIMENT - 32 LEVELS"),
    "tnt.wad": ("TNT: EVILUTION", "FINAL DOOM - 32 LEVELS"),
}


class RefusalError(Exception):
    """Uma trava de seguranca recusou a gravacao."""


class Node(TypedDict, total=False):
    """No da arvore de dispositivos devolvida pelo lsblk."""

    name: str
    path: Required[str]
    type: str
    size: Required[int | str]
    rm: object
    hotplug: object
    tran: str | None
    mountpoints: list[object] | None
    start: int | str | None
    pkname: str | None
    children: list[Node]


@dataclass(frozen=True)
class WadEntry:
    """Uma linha do indice de WADs."""

    kind: int
    name: str
    offset: int
    size: int
    map_id: int


class BuiltImage(NamedTuple):
    """Cabecalho e indice montados, com os dados do payload."""

    data: bytes
    payload_sector: int
    size: int
    payload_crc: int


@dataclass(frozen=True)
class Source:
    """Arquivos de entrada e posicoes da gravacao."""

    wads: Path
    index: Path
    header_sector: int
    dest_addr: int


@dataclass(frozen=True)
class Options:
    """Argumentos da linha de comando."""

    target: str
    source: Source
    dry_run: bool
    destroy_existing: bool
    confirm: str | None


def crc32(data: bytes, crc: int = 0) -> int:
    """Calcula o CRC-32 IEEE (o do zlib), continuando de `crc`.

    Parameters
    ----------
    data : bytes
        Dados a somar.
    crc : int, optional
        CRC anterior, por padrao 0.

    Returns
    -------
    int
        O CRC-32 de 32 bits.
    """
    return zlib.crc32(data, crc) & 0xFFFFFFFF


def fixed(text: str, size: int) -> bytes:
    """Ajusta o texto ASCII a `size` bytes.

    O texto termina em zero e e completado com zeros.

    Parameters
    ----------
    text : str
        Texto ASCII.
    size : int
        Tamanho do campo em bytes.

    Returns
    -------
    bytes
        O campo de `size` bytes.
    """
    raw = text.encode("ascii")[: size - 1]
    return raw + bytes(size - len(raw))


def read_index(path: Path) -> list[WadEntry]:
    """Le o wads.index.tsv que o scripts/wads.sh escreve.

    Cada linha traz tipo, nome, deslocamento, tamanho e mapa.

    Parameters
    ----------
    path : Path
        Caminho do wads.index.tsv.

    Returns
    -------
    list[WadEntry]
        As entradas do indice.

    Raises
    ------
    RefusalError
        Se o indice nao tiver de 1 a 32 WADs.
    """
    entries: list[WadEntry] = []
    for line in path.read_text(encoding="ascii").splitlines():
        if not line.strip():
            continue
        kind, name, offset, size, map_text = [*line.split("\t"), ""][:5]
        entries.append(
            WadEntry(
                kind=0 if kind == "iwad" else 1,
                name=name.lower(),
                offset=int(offset),
                size=int(size),
                map_id=int(map_text) if map_text else 0,
            )
        )
    if not entries or len(entries) > MAX_WADS:
        raise RefusalError(f"{path}: {len(entries)} WADs (1 a {MAX_WADS})")
    return entries


def index_record(
    entry: WadEntry, payload: bytes, payload_sector: int
) -> bytes:
    """Monta o registro do indice de uma WAD.

    Parameters
    ----------
    entry : WadEntry
        Linha do indice.
    payload : bytes
        Conteudo do wads.bin.
    payload_sector : int
        Setor onde o payload comeca.

    Returns
    -------
    bytes
        O registro, completado ate o multiplo de 128 bytes.

    Raises
    ------
    RefusalError
        Se a WAD ficar fora do wads.bin.
    """
    offset, size = entry.offset, entry.size
    if offset % WAD_ALIGN_BYTES != 0 or offset + size > len(payload):
        raise RefusalError(
            f"{entry.name}: deslocamento {offset} ou tamanho {size} "
            "fora do wads.bin"
        )
    stem = entry.name.removesuffix(".wad").upper()
    title, subtitle = (stem, "")
    if entry.kind == 0:
        title, subtitle = TITLES.get(entry.name, (stem, ""))
    record = (
        fixed(entry.name, NAME_BYTES)
        + fixed(title, TITLE_BYTES)
        + fixed(subtitle, SUBTITLE_BYTES)
    )
    record += struct.pack(
        "<IIIBBHI",
        payload_sector + offset // SECTOR,
        size,
        crc32(payload[offset : offset + size]),
        entry.kind,
        entry.map_id,
        0,
        offset,
    )
    return record + bytes(-len(record) % ENTRY_BYTES)


def build_image(
    wads: Path, index: Path, header_sector: int, dest_addr: int
) -> BuiltImage:
    """Monta cabecalho e indice.

    Parameters
    ----------
    wads : Path
        Caminho do wads.bin.
    index : Path
        Caminho do wads.index.tsv.
    header_sector : int
        Setor do cabecalho.
    dest_addr : int
        Destino na SDRAM (modo SD=load).

    Returns
    -------
    BuiltImage
        Os bytes de H ate o fim do indice, o setor do payload, o
        tamanho e o CRC-32 do payload.
    """
    payload = wads.read_bytes()
    entries = read_index(index)
    count = len(entries)
    index_sectors = (count + ENTRIES_PER_SECTOR - 1) // ENTRIES_PER_SECTOR
    payload_sector = (
        (header_sector + 1 + index_sectors + PAYLOAD_ALIGN_SECTORS - 1)
        // PAYLOAD_ALIGN_SECTORS
        * PAYLOAD_ALIGN_SECTORS
    )
    body = bytearray()
    for entry in entries:
        body += index_record(entry, payload, payload_sector)
    body += bytes(index_sectors * SECTOR - len(body))
    payload_crc = crc32(payload)
    head = struct.pack(
        "<IIHHIIIIIII",
        MAGIC0,
        MAGIC1,
        VERSION,
        FLAG_PAYLOAD,
        count,
        index_sectors,
        payload_sector,
        len(payload),
        dest_addr,
        payload_crc,
        crc32(bytes(body)),
    )
    head += bytes(HEADER_BYTES - len(head))
    head += struct.pack("<I", crc32(head))
    return BuiltImage(
        head + bytes(body), payload_sector, len(payload), payload_crc
    )


def lsblk_tree(device: str) -> Node:
    """Descreve o disco e as suas particoes pelo lsblk.

    Parameters
    ----------
    device : str
        Caminho do dispositivo em /dev.

    Returns
    -------
    Node
        No do disco, com tamanho, montagem, removivel, transporte e
        inicio das particoes.

    Raises
    ------
    RefusalError
        Se o lsblk nao devolver exatamente um dispositivo.
    """
    out = subprocess.run(
        [
            "lsblk",
            "-J",
            "-b",
            "-o",
            "NAME,PATH,TYPE,SIZE,RM,HOTPLUG,TRAN,MOUNTPOINTS,START,PKNAME",
            device,
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    nodes = cast("list[Node]", json.loads(out)["blockdevices"])
    if len(nodes) != 1:
        raise RefusalError(f"lsblk nao achou {device}")
    return nodes[0]


def is_card(node: Node, name: str) -> bool:
    """Diz se o disco e cartao SD/MMC ou disco removivel.

    O disco do sistema nunca passa.

    Parameters
    ----------
    node : Node
        No do disco no lsblk.
    name : str
        Nome do disco (por exemplo, mmcblk0).

    Returns
    -------
    bool
        True se for cartao (mmcblk) ou removivel/hotplug.
    """
    sysfs = Path("/sys/block") / name
    removable = (
        str(node.get("rm")) in TRUE_TEXTS
        or str(node.get("hotplug")) in TRUE_TEXTS
    )
    return removable or (
        name.startswith("mmcblk") and (sysfs / "device").exists()
    )


def check_disk(node: Node, real: str, payload_end_bytes: int) -> int:
    """Confere que o no e um disco inteiro de cartao com tamanho valido.

    Parameters
    ----------
    node : Node
        No do disco no lsblk.
    real : str
        Caminho real do dispositivo.
    payload_end_bytes : int
        Fim da gravacao, em bytes.

    Returns
    -------
    int
        Tamanho do disco em bytes.

    Raises
    ------
    RefusalError
        Se nao for disco inteiro, nao for cartao ou nao couber.
    """
    if node.get("type") != "disk":
        raise RefusalError(
            f"{real} e {node.get('type')}, nao um disco inteiro "
            "(nomeie /dev/mmcblk0, nao a particao)"
        )
    if not is_card(node, Path(real).name):
        raise RefusalError(
            f"{real} nao e cartao SD/MMC nem disco removivel "
            "(RM/HOTPLUG = 0): recusado"
        )
    size = int(node["size"])
    if size > MAX_DISK_BYTES:
        raise RefusalError(
            f"{real} tem {size} bytes: grande demais para ser um cartao"
        )
    if size < payload_end_bytes:
        raise RefusalError(
            f"{real} tem {size} bytes e a gravacao precisa de "
            f"{payload_end_bytes}"
        )
    return size


def check_not_in_use(node: Node, real: str) -> None:
    """Confere que nenhuma particao esta montada nem serve de swap.

    Parameters
    ----------
    node : Node
        No do disco no lsblk.
    real : str
        Caminho real do dispositivo.

    Raises
    ------
    RefusalError
        Se houver particao montada ou o disco for usado como swap.
    """
    mounted = [
        str(m)
        for n in [node, *node.get("children", [])]
        for m in (n.get("mountpoints") or [])
        if m
    ]
    if mounted:
        raise RefusalError(
            f"{real} tem particoes montadas ({', '.join(mounted)}): "
            "desmonte primeiro"
        )
    swaps = Path("/proc/swaps").read_text(encoding="utf-8").splitlines()
    for line in swaps[1:]:
        if line.split()[0].startswith(real):
            raise RefusalError(f"{real} e usado como swap")


def check_partitions(
    node: Node, payload_end_bytes: int, header_sector: int, destroy: bool
) -> list[str]:
    """Confere as particoes que a regiao a gravar cruza.

    Parameters
    ----------
    node : Node
        No do disco no lsblk.
    payload_end_bytes : int
        Fim da gravacao, em bytes.
    header_sector : int
        Setor do cabecalho.
    destroy : bool
        Se aceita apagar as particoes cruzadas.

    Returns
    -------
    list[str]
        Linhas do plano, uma por particao apagada.

    Raises
    ------
    RefusalError
        Se cruzar uma particao e `destroy` for falso.
    """
    lines: list[str] = []
    first = header_sector * SECTOR
    for child in node.get("children", []):
        start = int(child.get("start") or 0) * SECTOR
        end = start + int(child["size"])
        if start >= payload_end_bytes or end <= first:
            continue
        if not destroy:
            raise RefusalError(
                f"a gravacao (setor {header_sector} em diante) cruza "
                f"a particao {child['path']} "
                f"(setores {start // SECTOR} a {end // SECTOR}): "
                "use --destroy-existing para apagar o que ha nela"
            )
        lines.append(
            f"APAGA a particao {child['path']} "
            "(e o setor 0, a tabela de particoes)"
        )
    return lines


def check_device(
    target: str, payload_end_bytes: int, header_sector: int, destroy: bool
) -> list[str]:
    """Aplica as travas de um dispositivo de bloco.

    Parameters
    ----------
    target : str
        Dispositivo de bloco nomeado pelo usuario.
    payload_end_bytes : int
        Fim da gravacao, em bytes.
    header_sector : int
        Setor do cabecalho.
    destroy : bool
        Se aceita apagar as particoes cruzadas.

    Returns
    -------
    list[str]
        As linhas do plano.

    Raises
    ------
    RefusalError
        Se alguma trava falhar.
    """
    real = str(Path(target).resolve())
    if not real.startswith("/dev/"):
        raise RefusalError(f"{target} nao e um dispositivo em /dev")
    node = lsblk_tree(real)
    size = check_disk(node, real, payload_end_bytes)
    check_not_in_use(node, real)
    lines = [
        f"dispositivo {real}: {size} bytes, tipo {node.get('type')}, "
        f"TRAN={node.get('tran')}"
    ]
    return lines + check_partitions(
        node, payload_end_bytes, header_sector, destroy
    )


def confirm(target: str, given: str | None) -> None:
    """Pede para digitar o nome do dispositivo (ou confere --confirm).

    Parameters
    ----------
    target : str
        Nome do dispositivo que sera gravado.
    given : str or None
        Valor de --confirm, se houver.

    Raises
    ------
    RefusalError
        Se a confirmacao faltar, diferir do alvo ou for cancelada.
    """
    if given is not None:
        if given != target:
            raise RefusalError(f"--confirm {given} difere do alvo {target}")
        return
    if not sys.stdin.isatty():
        raise RefusalError(
            "sem terminal para confirmar: passe --confirm IGUAL_AO_ALVO "
            "ou rode num terminal"
        )
    typed = input(
        f"Digite {target} para gravar (qualquer outra coisa cancela): "
    )
    if typed.strip() != target:
        raise RefusalError("cancelado")


def write_all(fd: int, offset: int, data: bytes) -> None:
    """Grava `data` por completo com pwrite.

    Parameters
    ----------
    fd : int
        Descritor de arquivo aberto para escrita.
    offset : int
        Posicao em bytes onde a gravacao comeca.
    data : bytes
        Dados a gravar.
    """
    view = memoryview(data)
    done = 0
    while done < len(view):
        done += os.pwrite(fd, view[done:], offset + done)


def parse_args() -> Options:
    """Le a linha de comando.

    Returns
    -------
    Options
        Os argumentos ja convertidos.
    """
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(
        description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument(
        "--target",
        required=True,
        help=(
            "dispositivo de bloco do cartao (disco inteiro) ou arquivo "
            "de imagem"
        ),
    )
    ap.add_argument("--wads", type=Path, default=here / "build-board/wads.bin")
    ap.add_argument(
        "--index", type=Path, default=here / "build-board/wads.index.tsv"
    )
    ap.add_argument("--header-sector", type=int, default=DEFAULT_HEADER_SECTOR)
    ap.add_argument(
        "--dest-addr",
        type=lambda s: int(s, 0),
        default=DEFAULT_DEST_ADDR,
        help="destino na SDRAM (modo SD=load)",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="faz todas as conferencias e mostra o plano, sem escrever",
    )
    ap.add_argument(
        "--destroy-existing",
        action="store_true",
        help="aceita apagar as particoes que a regiao cruza",
    )
    ap.add_argument(
        "--confirm", help="repete o nome do alvo no lugar de digita-lo"
    )
    args = ap.parse_args()
    source = Source(
        wads=args.wads,
        index=args.index,
        header_sector=args.header_sector,
        dest_addr=args.dest_addr,
    )
    return Options(
        target=args.target,
        source=source,
        dry_run=args.dry_run,
        destroy_existing=args.destroy_existing,
        confirm=args.confirm,
    )


def build_plan(opts: Options, built: BuiltImage, end_bytes: int) -> list[str]:
    """Monta as primeiras linhas do plano de gravacao.

    Parameters
    ----------
    opts : Options
        Argumentos da linha de comando.
    built : BuiltImage
        Cabecalho, indice e dados do payload.
    end_bytes : int
        Fim da gravacao, em bytes.

    Returns
    -------
    list[str]
        As linhas do plano.
    """
    index_sectors = len(built.data) // SECTOR - 1
    return [
        f"payload {opts.source.wads} ({built.size} bytes, "
        f"CRC-32 {built.payload_crc:08x}) no setor {built.payload_sector}",
        f"cabecalho no setor {opts.source.header_sector}, "
        f"indice com {index_sectors} setor(es)",
        f"a gravacao ocupa os bytes {opts.source.header_sector * SECTOR} "
        f"a {end_bytes} ({end_bytes / 1e6:.1f} MB)",
    ]


def classify_target(opts: Options, end_bytes: int, plan: list[str]) -> bool:
    """Classifica o alvo e acrescenta as suas linhas ao plano.

    Parameters
    ----------
    opts : Options
        Argumentos da linha de comando.
    end_bytes : int
        Fim da gravacao, em bytes.
    plan : list[str]
        Plano a completar.

    Returns
    -------
    bool
        True se o alvo for um dispositivo de bloco.

    Raises
    ------
    RefusalError
        Se o alvo existir e nao for bloco nem arquivo comum.
    """
    target = Path(opts.target)
    mode = target.stat().st_mode if target.exists() else None
    if mode is not None and stat.S_ISBLK(mode):
        plan += check_device(
            opts.target,
            end_bytes,
            opts.source.header_sector,
            opts.destroy_existing,
        )
        return True
    if mode is not None and not stat.S_ISREG(mode):
        raise RefusalError(
            f"{opts.target} nao e dispositivo de bloco nem arquivo comum"
        )
    plan.append(
        f"arquivo de imagem {opts.target} "
        "(criado ou estendido; sem travas de disco)"
    )
    return False


def copy_payload(fd: int, wads: Path, payload_sector: int) -> None:
    """Copia o wads.bin para o payload, mostrando o progresso.

    Parameters
    ----------
    fd : int
        Descritor de arquivo do alvo.
    wads : Path
        Caminho do wads.bin.
    payload_sector : int
        Setor onde o payload comeca.
    """
    start = payload_sector * SECTOR
    with wads.open("rb") as src:
        offset = start
        while chunk := src.read(CHUNK):
            write_all(fd, offset, chunk)
            offset += len(chunk)
            print(f"\r{(offset - start) >> MIB_SHIFT} MiB", end="", flush=True)


def verify(fd: int, opts: Options, built: BuiltImage) -> None:
    """Le de volta o cabecalho e o payload e compara os CRC-32.

    Parameters
    ----------
    fd : int
        Descritor de arquivo do alvo.
    opts : Options
        Argumentos da linha de comando.
    built : BuiltImage
        Cabecalho, indice e dados do payload.

    Raises
    ------
    RefusalError
        Se o que foi lido de volta diferir do gravado.
    """
    head = os.pread(fd, len(built.data), opts.source.header_sector * SECTOR)
    if head != built.data:
        raise RefusalError("o cabecalho lido de volta difere do gravado")
    crc, left, offset = 0, built.size, built.payload_sector * SECTOR
    while left:
        data = os.pread(fd, min(CHUNK, left), offset)
        crc = crc32(data, crc)
        left -= len(data)
        offset += len(data)
    if crc != built.payload_crc:
        raise RefusalError(
            f"CRC-32 lido de volta {crc:08x} difere de {built.payload_crc:08x}"
        )


def write_image(
    opts: Options, built: BuiltImage, end_bytes: int, is_device: bool
) -> None:
    """Grava cabecalho, indice e payload no alvo e confere o resultado.

    Parameters
    ----------
    opts : Options
        Argumentos da linha de comando.
    built : BuiltImage
        Cabecalho, indice e dados do payload.
    end_bytes : int
        Fim da gravacao, em bytes.
    is_device : bool
        True se o alvo for um dispositivo de bloco.
    """
    flags = os.O_RDWR | (0 if is_device else os.O_CREAT)
    fd = os.open(
        opts.target, flags | (os.O_SYNC if is_device else 0), FILE_MODE
    )
    try:
        if is_device and opts.destroy_existing:
            write_all(fd, 0, bytes(SECTOR))
        if not is_device:
            os.ftruncate(fd, max(os.fstat(fd).st_size, end_bytes))
        write_all(fd, opts.source.header_sector * SECTOR, built.data)
        copy_payload(fd, opts.source.wads, built.payload_sector)
        os.fsync(fd)
        print()
        verify(fd, opts, built)
    finally:
        os.close(fd)


def main() -> int:
    """Executa a gravacao ou o ensaio.

    Returns
    -------
    int
        Codigo de saida do processo.
    """
    opts = parse_args()
    built = build_image(
        opts.source.wads,
        opts.source.index,
        opts.source.header_sector,
        opts.source.dest_addr,
    )
    end_bytes = (built.payload_sector * SECTOR) + (
        built.size + SECTOR - 1
    ) // SECTOR * SECTOR
    plan = build_plan(opts, built, end_bytes)
    is_device = classify_target(opts, end_bytes, plan)
    print("\n".join(plan))
    if opts.dry_run:
        print("ENSAIO: nada foi escrito.")
        return 0
    if is_device:
        confirm(opts.target, opts.confirm)
    write_image(opts, built, end_bytes, is_device)
    print(f"gravado e conferido: CRC-32 {built.payload_crc:08x}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RefusalError as error:
        print(f"RECUSADO: {error}", file=sys.stderr)
        sys.exit(EXIT_REFUSED)
