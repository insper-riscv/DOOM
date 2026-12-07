#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: Apache-2.0
# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
"""Monta o conjunto de WADs do menu a partir de uma pasta de WADs.

Usado pelo build com MENU=1 (build.sh ou build.py).

Uso: uv run scripts/wads.py PASTA_DE_SAIDA

Variáveis de ambiente:

WAD_DIR
    Pasta onde estão as WADs (procura até 4 níveis abaixo, sem
    diferenciar maiúsculas de minúsculas); se não vier, usa a que o
    ``fetch.py --wad-dir`` guardou em .wad-dir.
ONDEMAND
    Com 1, só empacota (wads.bin alinhado a 4 KiB) para o cartão
    microSD (SD=demand): a tabela guarda o deslocamento de cada WAD no
    wads.bin no lugar de um endereço da SDRAM, não confere o limite da
    SDRAM e escreve wads.index.tsv (entrada do scripts/sdwrite.py). O
    conjunto inteiro (doom doom2 plutonia tnt master) cabe.
WAD_SET
    Jogos do menu, em ordem (padrão "doom doom2 plutonia master"): doom,
    doom2, plutonia, tnt e master. O master (Master Levels) usa o
    doom2.wad como base e exige o doom2 no conjunto.

Escreve em PASTA_DE_SAIDA:

wads.bin
    As WADs em sequência, cada uma alinhada a 4 KiB; é a única imagem
    que o load-ram leva à SDRAM.
wad_table.h
    A tabela que o jogo e o menu leem (nome, endereço e tamanho de cada
    WAD, e as entradas do menu).
wads.env
    O mapa da SDRAM que o build usa (WAD_ADDR, WAD_SIZE, FB_ADDR,
    HEAP_START, MEASURE_ADDR).
wads.txt
    O resumo legível, com o SHA-256 de cada arquivo.

O mapa cabe numa SDRAM de 64 MB: a imagem do jogo em 0x40000000 (até
1 MiB), as WADs em 0x40100000, depois o framebuffer, o heap de 7 MB e o
bloco de medição, que terminam antes dos 64 KiB de backup do .data em
0x43800000 e da pilha, perto do topo.
"""

import hashlib
import os
import re
import shutil
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

DEFAULT_WAD_SET = "doom doom2 plutonia master"
# Base das WADs na SDRAM; com ONDEMAND não há WAD na SDRAM e o
# orçamento da imagem do jogo (código, dados e bss, com o buffer do
# cartão) sobe para 2 MiB.
WAD_BASE = 0x40100000
WAD_BASE_ONDEMAND = 0x40200000
ALIGN = 4096
# Fim da área das WADs mais framebuffer, heap e bloco de medição.
LIMIT = 0x43780000
FB_RESERVE = 0x40000
HEAP_RESERVE = 7 * 1024 * 1024
MEASURE_ADDR = "0x43780000"
FB_BYTES = 256000
# Profundidade máxima da busca das WADs e das fases do Master Levels.
MAX_DEPTH = 4
MASTER_DEPTH = 3
IWADS = ("doom", "doom2", "plutonia", "tnt")
# Título e descrição de cada jogo, na ordem do menu.
GAMES = {
    "doom": ("ULTIMATE DOOM", "4 EPISODES - 36 LEVELS"),
    "doom2": ("DOOM II", "HELL ON EARTH - 32 LEVELS"),
    "plutonia": (
        "PLUTONIA",
        "THE PLUTONIA EXPERIMENT - 32 LEVELS",
    ),
    "tnt": ("TNT: EVILUTION", "FINAL DOOM - 32 LEVELS"),
}
MASTER_LINE = '    { "MASTER LEVELS", "20 EXTRA LEVELS FOR DOOM II", -1 },'
MASTER_NAME = "master"
MAP_RE = re.compile(r"^.*MAP([0-9][0-9]*).*$", re.IGNORECASE)
LEADING_ZEROS_RE = re.compile(r"^0*([0-9])")
HEADER_COMMENT = "Gerado por scripts/wads.sh: nao edite."
# Código de saída de erro de uso na linha de comando.
EXIT_USAGE = 2


class WadsError(Exception):
    """Erro que termina o script com a mensagem no stderr."""


@dataclass(frozen=True)
class Entry:
    """Uma WAD que entra no empacotamento.

    Attributes
    ----------
    kind : str
        ``iwad`` para o jogo base ou ``pwad`` para uma fase do Master.
    name : str
        Nome do jogo (iwad) ou nome do arquivo (pwad).
    path : Path
        Caminho do arquivo no disco.
    map_number : str
        Número do mapa em que o pwad entra, vazio para o iwad.
    """

    kind: str
    name: str
    path: Path
    map_number: str

    @property
    def fname(self) -> str:
        """Nome do arquivo, como o jogo o abre."""
        return f"{self.name}.wad" if self.kind == "iwad" else self.name


@dataclass(frozen=True)
class Layout:
    """O mapa da SDRAM calculado para o conjunto.

    Attributes
    ----------
    wad_size : int
        Tamanho do wads.bin, com o alinhamento entre as WADs.
    fb_addr : int
        Endereço do framebuffer.
    heap_start : int
        Início do heap.
    heap_end : int
        Fim do heap.
    wad_end : int
        Fim da área das WADs, alinhado.
    """

    wad_size: int
    fb_addr: int
    heap_start: int
    heap_end: int
    wad_end: int


def find_files(root: Path, depth: int, wanted: str) -> list[Path]:
    """Acha arquivos pelo nome, como `find -L -maxdepth N -iname`.

    Parameters
    ----------
    root : Path
        Pasta de onde partir a busca.
    depth : int
        Profundidade máxima dos arquivos sob a pasta, contada com os
        arquivos da própria pasta no nível 1.
    wanted : str
        Nome do arquivo, sem diferenciar maiúsculas de minúsculas.

    Returns
    -------
    list[Path]
        Caminhos achados, em ordem.
    """
    found: list[str] = []
    for here, dirs, names in os.walk(root, followlinks=True):
        level = len(Path(here).relative_to(root).parts)
        if level + 1 >= depth:
            dirs.clear()
        found.extend(
            str(Path(here, name))
            for name in names
            if name.casefold() == wanted.casefold()
            and Path(here, name).is_file()
        )
    return [Path(item) for item in sorted(found)]


def find_first(root: Path, depth: int, wanted: str) -> Path | None:
    """Acha o primeiro arquivo, em ordem, com o nome pedido.

    Parameters
    ----------
    root : Path
        Pasta de onde partir a busca.
    depth : int
        Profundidade máxima da busca.
    wanted : str
        Nome do arquivo, sem diferenciar maiúsculas de minúsculas.

    Returns
    -------
    Path | None
        O primeiro caminho achado ou None.
    """
    hits = find_files(root, depth, wanted)
    return hits[0] if hits else None


def resolve_wad_dir() -> str:
    """Descobre a pasta das WADs pela variável ou pelo .wad-dir.

    Returns
    -------
    str
        A pasta das WADs.

    Raises
    ------
    WadsError
        Se a pasta não vier ou não existir.
    """
    wad_dir = os.environ.get("WAD_DIR", "")
    marker = Path(".wad-dir")
    if not wad_dir and marker.is_file():
        wad_dir = marker.read_text(encoding="utf-8").rstrip("\n")
    if not wad_dir or not Path(wad_dir).is_dir():
        raise WadsError(
            "WAD_DIR ausente ou nao e uma pasta: rode "
            "uv run fetch.py --wad-dir PASTA (ou exporte WAD_DIR)"
        )
    return wad_dir


def append_entry(list_file: Path, entry: Entry) -> None:
    """Acrescenta uma entrada ao wads.list.

    Parameters
    ----------
    list_file : Path
        O arquivo wads.list.
    entry : Entry
        A entrada a acrescentar.
    """
    fields = [entry.kind, entry.name, str(entry.path)]
    if entry.kind == "pwad":
        fields.append(entry.map_number)
    with list_file.open("a", encoding="utf-8") as handle:
        handle.write("\t".join(fields) + "\n")


def master_map_number(line: str) -> str:
    """Tira o número do mapa de uma linha do DOOM2.MAP.

    Parameters
    ----------
    line : str
        Linha no formato ``nome.wad: MAPnn``.

    Returns
    -------
    str
        O número do mapa, sem zeros à esquerda.
    """
    number = MAP_RE.sub(r"\1", line, count=1)
    return LEADING_ZEROS_RE.sub(r"\1", number, count=1)


def master_entries(wad_dir: str, wad_dir_path: Path) -> Iterator[Entry]:
    """Lê o DOOM2.MAP do Master Levels e acha as WADs das fases.

    Parameters
    ----------
    wad_dir : str
        Pasta das WADs, como veio, para as mensagens.
    wad_dir_path : Path
        A mesma pasta, como caminho.

    Yields
    ------
    Entry
        As fases do Master Levels, na ordem do DOOM2.MAP, uma a uma,
        para que um erro numa fase deixe no wads.list as anteriores.

    Raises
    ------
    WadsError
        Se faltar o DOOM2.MAP, uma fase ou a lista de fases.
    """
    master_map = find_first(wad_dir_path, MAX_DEPTH, "doom2.map")
    if master_map is None:
        raise WadsError(
            f"master: nao achei o DOOM2.MAP do Master Levels em {wad_dir}"
        )
    master_dir = master_map.parent
    data = master_map.read_bytes().decode("utf-8", errors="surrogateescape")
    count = 0
    for raw in data.split("\n"):
        if ".wad:" not in raw.casefold():
            continue
        line = raw.replace("\r", "")
        name = line.split(":", 1)[0].lower()
        found = find_first(master_dir, MASTER_DEPTH, name)
        if found is None:
            raise WadsError(
                f"master: {name} do DOOM2.MAP nao esta em {master_dir}"
            )
        number = master_map_number(line)
        if not number.isdigit():
            raise WadsError(f"master: linha sem MAPnn no DOOM2.MAP: {line}")
        count += 1
        yield Entry("pwad", name, found, number)
    if count == 0:
        raise WadsError(
            f"master: o DOOM2.MAP de {master_map} nao listou nenhuma fase"
        )


def game_entry(game: str, root: Path, wad_dir: str) -> Entry | None:
    """Acha a WAD de um jogo do conjunto.

    Parameters
    ----------
    game : str
        Nome do jogo do WAD_SET.
    root : Path
        Pasta das WADs.
    wad_dir : str
        A mesma pasta, como veio, para as mensagens.

    Returns
    -------
    Entry | None
        A entrada do jogo, ou None para o master.

    Raises
    ------
    WadsError
        Se o jogo for desconhecido ou a WAD faltar.
    """
    if game == MASTER_NAME:
        return None
    if game not in IWADS:
        raise WadsError(
            f"WAD_SET: jogo desconhecido '{game}' (use doom, doom2, "
            "plutonia, tnt, master)"
        )
    found = find_first(root, MAX_DEPTH, f"{game}.wad")
    if found is None:
        raise WadsError(f"{game}.wad nao esta em {wad_dir}")
    return Entry("iwad", game, found, "")


def check_master_base(wad_set: list[str]) -> None:
    """Confere que o conjunto com master tem o doom2 como base.

    Parameters
    ----------
    wad_set : list[str]
        Jogos do menu, em ordem.

    Raises
    ------
    WadsError
        Se o doom2 não estiver no conjunto.
    """
    if "doom2" not in wad_set:
        raise WadsError(
            "master (Master Levels) usa o doom2.wad como base: "
            "ponha doom2 no WAD_SET"
        )


def collect_entries(
    wad_set: list[str], wad_dir: str, list_file: Path
) -> list[Entry]:
    """Monta a lista de WADs do conjunto, gravando o wads.list.

    Parameters
    ----------
    wad_set : list[str]
        Jogos do menu, em ordem.
    wad_dir : str
        Pasta das WADs.
    list_file : Path
        O arquivo wads.list, que recebe as entradas.

    Returns
    -------
    list[Entry]
        As WADs, em ordem de empacotamento.

    Raises
    ------
    WadsError
        Se um jogo faltar, for desconhecido ou o master estiver mal
        configurado.
    """
    root = Path(wad_dir)
    entries: list[Entry] = []
    for game in wad_set:
        entry = game_entry(game, root, wad_dir)
        if entry is not None:
            entries.append(entry)
            append_entry(list_file, entry)
    if MASTER_NAME in wad_set:
        check_master_base(wad_set)
        for entry in master_entries(wad_dir, root):
            entries.append(entry)
            append_entry(list_file, entry)
    return entries


def file_sha256(path: Path) -> str:
    """Calcula o SHA-256 de um arquivo.

    Parameters
    ----------
    path : Path
        Arquivo a ler.

    Returns
    -------
    str
        Hash em hexadecimal.
    """
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def pack(entries: list[Entry], out: Path, ondemand: bool) -> list[str]:
    """Junta as WADs no wads.bin e escreve os arquivos de apoio.

    Parameters
    ----------
    entries : list[Entry]
        As WADs, em ordem.
    out : Path
        Pasta de saída.
    ondemand : bool
        Se vale o modo ONDEMAND (a tabela guarda deslocamentos).

    Returns
    -------
    list[str]
        As linhas do wad_table.h.body, uma por WAD; o tamanho total do
        wads.bin é o deslocamento depois da última WAD, que o chamador
        lê do wads.bin.
    """
    base = WAD_BASE_ONDEMAND if ondemand else WAD_BASE
    offset = 0
    summary: list[str] = []
    body: list[str] = []
    index: list[str] = []
    with (out / "wads.bin").open("wb") as blob:
        for entry in entries:
            size = entry.path.stat().st_size
            pad = (ALIGN - offset % ALIGN) % ALIGN
            blob.write(bytes(pad))
            offset += pad
            addr = offset if ondemand else base + offset
            index.append(
                f"{entry.kind}\t{entry.fname}\t{offset}\t{size}\t"
                f"{entry.map_number}\n"
            )
            with entry.path.open("rb") as source:
                shutil.copyfileobj(source, blob)
            summary.append(
                f"{entry.fname:<14} {size:10d} bytes  0x{addr:08X}  "
                f"sha256 {file_sha256(entry.path)}\n"
            )
            body.append(
                f'    {{ "{entry.fname}", 0x{addr:08X}U, {size}U }},\n'
            )
            offset += size
    (out / "wads.txt").write_text("".join(summary), encoding="utf-8")
    (out / "wads.index.tsv").write_text("".join(index), encoding="utf-8")
    (out / "wad_table.h.body").write_text("".join(body), encoding="utf-8")
    return body


def compute_layout(wad_size: int, ondemand: bool) -> Layout:
    """Calcula o mapa da SDRAM a partir do tamanho do wads.bin.

    Parameters
    ----------
    wad_size : int
        Tamanho do wads.bin.
    ondemand : bool
        Se vale o modo ONDEMAND (sem WAD na SDRAM).

    Returns
    -------
    Layout
        O mapa calculado.
    """
    base = WAD_BASE_ONDEMAND if ondemand else WAD_BASE
    wad_end = (base + wad_size + ALIGN - 1) // ALIGN * ALIGN
    if ondemand:
        # Sem WAD na SDRAM: o framebuffer vem logo depois da imagem do
        # jogo, que cabe em 2 MiB.
        wad_end = base
    heap_start = wad_end + FB_RESERVE
    return Layout(
        wad_size, wad_end, heap_start, heap_start + HEAP_RESERVE, wad_end
    )


def check_fits(layout: Layout, summary: str) -> None:
    """Confere que o conjunto cabe na SDRAM.

    Parameters
    ----------
    layout : Layout
        O mapa calculado.
    summary : str
        O conteúdo do wads.txt, mostrado se não couber.

    Raises
    ------
    WadsError
        Se o heap terminar acima do limite da SDRAM.
    """
    if layout.heap_end > LIMIT:
        raise WadsError(
            "as WADs nao cabem na SDRAM com o heap de 7 MB: terminam em "
            f"0x{layout.wad_end:08X} e o heap iria ate "
            f"0x{layout.heap_end:08X}, acima de 0x{LIMIT:08X}.\n"
            "tire um jogo do WAD_SET (por exemplo troque plutonia por "
            "tnt, ou tire o master)\n" + summary.rstrip("\n")
        )


def index_of(entries: list[Entry], fname: str) -> int:
    """Devolve o índice de uma WAD na tabela, ou -1.

    Parameters
    ----------
    entries : list[Entry]
        As WADs, em ordem.
    fname : str
        Nome do arquivo, em minúsculas.

    Returns
    -------
    int
        O índice da primeira WAD com esse nome, ou -1.
    """
    names = [entry.fname for entry in entries]
    return names.index(fname) if fname in names else -1


def games_lines(entries: list[Entry], wad_set: list[str]) -> list[str]:
    """Monta as linhas dos jogos do menu.

    Parameters
    ----------
    entries : list[Entry]
        As WADs, em ordem.
    wad_set : list[str]
        Jogos do menu, em ordem.

    Returns
    -------
    list[str]
        Uma linha por jogo, com o master por último se houver.
    """
    lines = [
        f'    {{ "{GAMES[game][0]}", "{GAMES[game][1]}", '
        f"{index_of(entries, game + '.wad')} }},"
        for game in wad_set
        if game in IWADS
    ]
    if MASTER_NAME in wad_set:
        lines.append(MASTER_LINE)
    return lines


def masters_lines(entries: list[Entry]) -> list[str]:
    """Monta as linhas das fases do Master Levels.

    Parameters
    ----------
    entries : list[Entry]
        As WADs, em ordem.

    Returns
    -------
    list[str]
        Uma linha por fase, ou a linha vazia se não houver nenhuma.
    """
    lines = [
        f'    {{ "{entry.name.removesuffix(".wad").upper()}", '
        f"{index_of(entries, entry.name)}, {int(entry.map_number)} }},"
        for entry in entries
        if entry.kind == "pwad"
    ]
    return lines or ['    { "", -1, 0 },']


def render_table(entries: list[Entry], wad_set: list[str], body: str) -> str:
    """Monta o texto do wad_table.h.

    Parameters
    ----------
    entries : list[Entry]
        As WADs, em ordem.
    wad_set : list[str]
        Jogos do menu, em ordem.
    body : str
        As linhas da tabela de WADs.

    Returns
    -------
    str
        O conteúdo do arquivo.
    """
    games = games_lines(entries, wad_set)
    has_master = MASTER_NAME in wad_set
    master_index = len(games) - 1 if has_master else -1
    master_iwad = index_of(entries, "doom2.wad") if has_master else -1
    masters = masters_lines(entries)
    count = sum(1 for entry in entries if entry.kind == "pwad")
    head = [
        f"/* {HEADER_COMMENT} */",
        "#ifndef DOOM_WAD_TABLE_H",
        "#define DOOM_WAD_TABLE_H",
        '#include "doom_menu.h"',
        f"#define DOOM_WAD_COUNT {len(entries)}",
        "static const struct doom_wad_entry doom_wad_table[DOOM_WAD_COUNT] =",
        "{",
    ]
    mid = [
        "};",
        "static const struct doom_menu_game doom_menu_games[] =",
        "{",
        *games,
        "};",
        f"#define DOOM_MENU_GAME_COUNT {len(games)}",
        f"#define DOOM_MENU_MASTER_INDEX {master_index}",
        f"#define DOOM_MENU_MASTER_IWAD {master_iwad}",
        "static const struct doom_menu_master doom_menu_masters[] =",
        "{",
        *masters,
        "};",
        f"#define DOOM_MENU_MASTER_COUNT {count}",
        "#endif",
    ]
    return "\n".join(head) + "\n" + body + "\n".join(mid) + "\n"


def render_env(layout: Layout, ondemand: bool) -> str:
    """Monta o texto do wads.env.

    Parameters
    ----------
    layout : Layout
        O mapa calculado.
    ondemand : bool
        Se vale o modo ONDEMAND.

    Returns
    -------
    str
        O conteúdo do arquivo.
    """
    base = WAD_BASE_ONDEMAND if ondemand else WAD_BASE
    flag = os.environ.get("ONDEMAND") or "0"
    return (
        f"# {HEADER_COMMENT}\n"
        f"WAD_ADDR=0x{base:08X}\n"
        f"WAD_SIZE={0 if ondemand else layout.wad_size}\n"
        f"SD_ONDEMAND={flag}\n"
        f"WADS_BIN_SIZE={layout.wad_size}\n"
        f"FB_ADDR=0x{layout.fb_addr:08X}\n"
        f"FB_BYTES={FB_BYTES}\n"
        f"HEAP_START=0x{layout.heap_start:08X}\n"
        f"MEASURE_ADDR={MEASURE_ADDR}\n"
    )


def build(out: Path) -> None:
    """Empacota as WADs e escreve todos os arquivos de saída.

    Parameters
    ----------
    out : Path
        Pasta de saída.
    """
    wad_set = (os.environ.get("WAD_SET") or DEFAULT_WAD_SET).split()
    wad_dir = resolve_wad_dir()
    ondemand = os.environ.get("ONDEMAND") == "1"
    out.mkdir(parents=True, exist_ok=True)
    list_file = out / "wads.list"
    list_file.write_text("", encoding="utf-8")
    entries = collect_entries(wad_set, wad_dir, list_file)
    body = "".join(pack(entries, out, ondemand))
    summary = (out / "wads.txt").read_text(encoding="utf-8")
    wad_size = (out / "wads.bin").stat().st_size
    layout = compute_layout(wad_size, ondemand)
    if not ondemand:
        check_fits(layout, summary)
    table = render_table(entries, wad_set, body)
    (out / "wad_table.h").write_text(table, encoding="utf-8")
    (out / "wad_table.h.body").unlink(missing_ok=True)
    (out / "wads.env").write_text(
        render_env(layout, ondemand), encoding="utf-8"
    )
    print(
        f"WADs do menu ({len(entries)} arquivos, {wad_size} bytes) "
        f"em {wad_dir}:"
    )
    print(summary, end="")
    print(
        f"framebuffer em 0x{layout.fb_addr:08X}, heap desde "
        f"0x{layout.heap_start:08X} (ate 0x{layout.heap_end:08X})"
    )


def main(args: list[str]) -> int:
    """Executa o script.

    Parameters
    ----------
    args : list[str]
        Argumentos da linha de comando, sem o nome do programa.

    Returns
    -------
    int
        Código de saída do programa.
    """
    os.chdir(Path(__file__).resolve().parent.parent)
    if not args or not args[0]:
        print("uso: scripts/wads.py PASTA_DE_SAIDA", file=sys.stderr)
        return EXIT_USAGE
    try:
        build(Path(args[0]))
    except WadsError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
