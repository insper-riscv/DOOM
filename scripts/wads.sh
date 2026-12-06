#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
#
# Monta o conjunto de WADs do menu (MENU=1 no build.sh) a partir de uma pasta
# com as suas WADs.
#
# Uso: scripts/wads.sh PASTA_DE_SAIDA
# Variáveis:
#   WAD_DIR     pasta onde estão as WADs (procura até 4 níveis abaixo, sem
#               diferenciar maiúsculas de minúsculas); se não vier, usa a que o
#               `fetch.sh --wad-dir` guardou em .wad-dir
#   ONDEMAND=1  só empacota (wads.bin alinhado a 4 KiB) para o cartão microSD
#               (SD=demand): a tabela guarda o deslocamento de cada WAD no
#               wads.bin no lugar de um endereço da SDRAM, não confere o limite
#               da SDRAM e escreve wads.index.tsv (entrada do
#               scripts/sdwrite.py). O conjunto inteiro (doom doom2 plutonia
#               tnt master) cabe
#   WAD_SET     jogos do menu, em ordem (padrão "doom doom2 plutonia master"):
#               doom, doom2, plutonia, tnt e master. O master (Master Levels)
#               usa o doom2.wad como base e exige o doom2 no conjunto
#
# Escreve em PASTA_DE_SAIDA:
#   wads.bin     as WADs em sequência, cada uma alinhada a 4 KiB; é a única
#                imagem que o load-ram leva à SDRAM
#   wad_table.h  a tabela que o jogo e o menu leem (nome, endereço e tamanho
#                de cada WAD, e as entradas do menu)
#   wads.env     o mapa da SDRAM que o build usa (WAD_ADDR, WAD_SIZE, FB_ADDR,
#                HEAP_START, MEASURE_ADDR)
#   wads.txt     o resumo legível, com o SHA-256 de cada arquivo
#
# O mapa que este script calcula cabe numa SDRAM de 64 MB: a imagem do jogo em
# 0x40000000 (até 1 MiB), as WADs em 0x40100000, depois o framebuffer, o heap
# de 7 MB e o bloco de medição, que terminam antes dos 64 KiB de backup do .data
# em 0x43800000 e da pilha, perto do topo.

set -euo pipefail
cd "$(dirname "$0")/.."

readonly OUT=${1:?uso: scripts/wads.sh PASTA_DE_SAIDA}
readonly WAD_SET=${WAD_SET:-doom doom2 plutonia master}
readonly TAB=$'\t'
WAD_DIR=${WAD_DIR:-}
if [[ -z ${WAD_DIR} && -f .wad-dir ]]; then
  WAD_DIR=$(cat .wad-dir)
fi
readonly ONDEMAND=${ONDEMAND:-0}

# Alinhamento de cada WAD no wads.bin.
readonly ALIGN=4096
# Fim da área das WADs mais framebuffer, heap e bloco de medição: tem de acabar
# antes disto.
readonly LIMIT=0x43780000
readonly FB_RESERVE=$((0x40000))
readonly HEAP_RESERVE=$((7 * 1024 * 1024))
readonly MEASURE_ADDR=0x43780000
readonly LIST="${OUT}/wads.list"

#######################################
# Acha um arquivo pelo nome, sem diferenciar maiúsculas de minúsculas.
# Globais:
#   WAD_DIR
# Argumentos:
#   Nome do arquivo.
# Saída:
#   O primeiro caminho encontrado, em ordem alfabética.
#######################################
find_wad() {
  find -L "${WAD_DIR}" -maxdepth 4 -type f -iname "$1" | sort | sed -n 1p
}

#######################################
# Título de um jogo no menu.
# Argumentos:
#   Nome do jogo (doom, doom2, plutonia ou tnt).
#######################################
title_of() {
  case "$1" in
    doom) echo "ULTIMATE DOOM" ;;
    doom2) echo "DOOM II" ;;
    plutonia) echo "PLUTONIA" ;;
    tnt) echo "TNT: EVILUTION" ;;
  esac
}

#######################################
# Descrição de um jogo no menu.
# Argumentos:
#   Nome do jogo (doom, doom2, plutonia ou tnt).
#######################################
subtitle_of() {
  case "$1" in
    doom) echo "4 EPISODES - 36 LEVELS" ;;
    doom2) echo "HELL ON EARTH - 32 LEVELS" ;;
    plutonia) echo "THE PLUTONIA EXPERIMENT - 32 LEVELS" ;;
    tnt) echo "FINAL DOOM - 32 LEVELS" ;;
  esac
}

#######################################
# Índice de um arquivo na lista de WADs.
# Globais:
#   LIST
# Argumentos:
#   Nome do arquivo (minúsculo).
# Saída:
#   O índice, ou -1 se o arquivo não está na lista.
#######################################
index_of() {
  local i=0
  local kind name path map fname
  while IFS="${TAB}" read -r kind name path map; do
    case "${kind}" in
      iwad) fname="${name}.wad" ;;
      pwad) fname="${name}" ;;
    esac
    if [[ ${fname} == "$1" ]]; then
      echo "${i}"
      return
    fi
    i=$((i + 1))
  done <"${LIST}"
  echo -1
}

#######################################
# Escreve em LIST as IWADs do WAD_SET e, para o master, as fases do Master
# Levels. Define HAS_MASTER e HAS_DOOM2.
#######################################
list_wads() {
  local game f
  : >"${LIST}"
  HAS_MASTER=0
  HAS_DOOM2=0
  for game in ${WAD_SET}; do
    case "${game}" in
      doom | doom2 | plutonia | tnt)
        f=$(find_wad "${game}.wad")
        if [[ -z ${f} ]]; then
          echo "${game}.wad nao esta em ${WAD_DIR}" >&2
          exit 1
        fi
        printf 'iwad\t%s\t%s\n' "${game}" "${f}" >>"${LIST}"
        if [[ ${game} == doom2 ]]; then
          HAS_DOOM2=1
        fi
        ;;
      master)
        HAS_MASTER=1
        ;;
      *)
        echo "WAD_SET: jogo desconhecido '${game}'" \
          "(use doom, doom2, plutonia, tnt, master)" >&2
        exit 1
        ;;
    esac
  done
}

#######################################
# Acrescenta a LIST as fases do Master Levels, lidas do DOOM2.MAP.
# Cada linha "nome.wad: MAPnn" diz em que fase o Master Levels entra; a linha
# seguinte só com "MAPnn" (teeth) é extra.
#######################################
list_master() {
  local master_map master_dir line name map f
  if [[ ${HAS_DOOM2} == 0 ]]; then
    echo "master (Master Levels) usa o doom2.wad como base:" \
      "ponha doom2 no WAD_SET" >&2
    exit 1
  fi
  master_map=$(find_wad doom2.map)
  if [[ -z ${master_map} ]]; then
    echo "master: nao achei o DOOM2.MAP do Master Levels em ${WAD_DIR}" >&2
    exit 1
  fi
  master_dir=$(dirname "${master_map}")
  while IFS= read -r line; do
    name=$(printf '%s' "${line}" | sed 's/:.*//' | tr '[:upper:]' '[:lower:]')
    map=$(printf '%s' "${line}" | sed 's/.*MAP\([0-9][0-9]*\).*/\1/I' \
      | sed 's/^0*\([0-9]\)/\1/')
    f=$(find -L "${master_dir}" -maxdepth 3 -type f -iname "${name}" \
      | sort | sed -n 1p)
    if [[ -z ${f} ]]; then
      echo "master: ${name} do DOOM2.MAP nao esta em ${master_dir}" >&2
      exit 1
    fi
    printf 'pwad\t%s\t%s\t%s\n' "${name}" "${f}" "${map}" >>"${LIST}"
  done < <(grep -i '\.wad:' "${master_map}" | tr -d '\r')
  if (($(grep -c '^pwad' "${LIST}") == 0)); then
    echo "master: o DOOM2.MAP de ${master_map} nao listou nenhuma fase" >&2
    exit 1
  fi
}

#######################################
# Escreve o wad_table.h, a partir da tabela já montada em HDR.
# Globais:
#   OUT, HDR, WAD_SET, HAS_MASTER, LIST, count
#######################################
write_table() {
  local game gcount=0 mcount=0 kind name path map title
  {
    echo "/* Gerado por scripts/wads.sh: nao edite. */"
    echo "#ifndef DOOM_WAD_TABLE_H"
    echo "#define DOOM_WAD_TABLE_H"
    echo "#include \"doom_menu.h\""
    echo "#define DOOM_WAD_COUNT ${count}"
    echo "static const struct doom_wad_entry doom_wad_table[DOOM_WAD_COUNT] ="
    echo "{"
    cat "${HDR}"
    echo "};"
    # Jogos do menu: título, descrição, índice da IWAD.
    echo "static const struct doom_menu_game doom_menu_games[] ="
    echo "{"
    for game in ${WAD_SET}; do
      case "${game}" in
        doom | doom2 | plutonia | tnt)
          printf '    { "%s", "%s", %d },\n' "$(title_of "${game}")" \
            "$(subtitle_of "${game}")" "$(index_of "${game}.wad")"
          gcount=$((gcount + 1))
          ;;
      esac
    done
    if [[ ${HAS_MASTER} == 1 ]]; then
      printf '    { "MASTER LEVELS", "20 EXTRA LEVELS FOR DOOM II", -1 },\n'
      gcount=$((gcount + 1))
    fi
    echo "};"
    echo "#define DOOM_MENU_GAME_COUNT ${gcount}"
    if [[ ${HAS_MASTER} == 1 ]]; then
      echo "#define DOOM_MENU_MASTER_INDEX $((gcount - 1))"
      echo "#define DOOM_MENU_MASTER_IWAD $(index_of doom2.wad)"
    else
      echo "#define DOOM_MENU_MASTER_INDEX -1"
      echo "#define DOOM_MENU_MASTER_IWAD -1"
    fi
    # Fases do Master Levels: título (o nome do arquivo), índice da WAD e mapa.
    echo "static const struct doom_menu_master doom_menu_masters[] ="
    echo "{"
    while IFS="${TAB}" read -r kind name path map; do
      if [[ ${kind} == pwad ]]; then
        title=$(printf '%s' "${name}" | sed 's/\.wad$//' \
          | tr '[:lower:]' '[:upper:]')
        printf '    { "%s", %d, %d },\n' "${title}" "$(index_of "${name}")" \
          "${map}"
        mcount=$((mcount + 1))
      fi
    done <"${LIST}"
    if ((mcount == 0)); then
      echo "    { \"\", -1, 0 },"
    fi
    echo "};"
    echo "#define DOOM_MENU_MASTER_COUNT ${mcount}"
    echo "#endif"
  } >"${OUT}/wad_table.h"
}

main() {
  local kind name path map fname size pad addr sum
  local wad_base=0x40100000
  if [[ -z ${WAD_DIR} || ! -d ${WAD_DIR} ]]; then
    echo "WAD_DIR ausente ou nao e uma pasta:" \
      "rode ./fetch.sh --wad-dir PASTA (ou exporte WAD_DIR)" >&2
    exit 1
  fi
  # ONDEMAND: sem WAD na SDRAM, o orçamento da imagem do jogo (código, dados e
  # bss, com o buffer do cartão) sobe para 2 MiB.
  if [[ ${ONDEMAND} == 1 ]]; then
    wad_base=0x40200000
  fi
  mkdir -p "${OUT}"

  list_wads
  if [[ ${HAS_MASTER} == 1 ]]; then
    list_master
  fi

  # Posiciona cada arquivo, em sequência, alinhado a 4 KiB.
  local txt="${OUT}/wads.txt"
  local blob="${OUT}/wads.bin"
  HDR="${OUT}/wad_table.h.body"
  : >"${txt}"
  : >"${blob}"
  : >"${OUT}/wads.index.tsv"
  : >"${HDR}"
  local offset=0
  count=0
  while IFS="${TAB}" read -r kind name path map; do
    size=$(wc -c <"${path}")
    case "${kind}" in
      iwad) fname="${name}.wad" ;;
      pwad) fname="${name}" ;;
    esac
    pad=$(((ALIGN - offset % ALIGN) % ALIGN))
    if ((pad != 0)); then
      head -c "${pad}" /dev/zero >>"${blob}"
      offset=$((offset + pad))
    fi
    if [[ ${ONDEMAND} == 1 ]]; then
      addr=${offset}
    else
      addr=$((wad_base + offset))
    fi
    printf '%s\t%s\t%s\t%s\t%s\n' "${kind}" "${fname}" "${offset}" "${size}" \
      "${map}" >>"${OUT}/wads.index.tsv"
    cat "${path}" >>"${blob}"
    sum=$(sha256sum "${path}" | cut -d' ' -f1)
    printf '%-14s %10d bytes  0x%08X  sha256 %s\n' "${fname}" "${size}" \
      "${addr}" "${sum}" >>"${txt}"
    printf '    { "%s", 0x%08XU, %uU },\n' "${fname}" "${addr}" "${size}" \
      >>"${HDR}"
    offset=$((offset + size))
    count=$((count + 1))
  done <"${LIST}"

  local wad_size=${offset}
  local wad_end=$(((wad_base + wad_size + ALIGN - 1) / ALIGN * ALIGN))
  if [[ ${ONDEMAND} == 1 ]]; then
    # Sem WAD na SDRAM: o framebuffer vem logo depois da imagem do jogo (que
    # cabe em 2 MiB).
    wad_end=${wad_base}
  fi
  local fb_addr=${wad_end}
  local heap_start=$((fb_addr + FB_RESERVE))
  local heap_end=$((heap_start + HEAP_RESERVE))
  if [[ ${ONDEMAND} != 1 ]] && ((heap_end > LIMIT)); then
    echo "as WADs nao cabem na SDRAM com o heap de 7 MB: terminam em" \
      "$(printf '0x%08X' "${wad_end}") e o heap iria ate" \
      "$(printf '0x%08X' "${heap_end}"), acima de" \
      "$(printf '0x%08X' "${LIMIT}")." >&2
    echo "tire um jogo do WAD_SET (por exemplo troque plutonia por tnt," \
      "ou tire o master)" >&2
    cat "${txt}" >&2
    exit 1
  fi

  write_table
  rm -f "${HDR}"

  local env_wad_size=${wad_size}
  if [[ ${ONDEMAND} == 1 ]]; then
    env_wad_size=0
  fi
  cat >"${OUT}/wads.env" <<EOF
# Gerado por scripts/wads.sh: nao edite.
WAD_ADDR=$(printf '0x%08X' "${wad_base}")
WAD_SIZE=${env_wad_size}
SD_ONDEMAND=${ONDEMAND}
WADS_BIN_SIZE=${wad_size}
FB_ADDR=$(printf '0x%08X' "${fb_addr}")
FB_BYTES=256000
HEAP_START=$(printf '0x%08X' "${heap_start}")
MEASURE_ADDR=${MEASURE_ADDR}
EOF

  echo "WADs do menu (${count} arquivos, ${wad_size} bytes) em ${WAD_DIR}:"
  cat "${txt}"
  echo "framebuffer em $(printf '0x%08X' "${fb_addr}")," \
    "heap desde $(printf '0x%08X' "${heap_start}")" \
    "(ate $(printf '0x%08X' "${heap_end}"))"
}

main "$@"
