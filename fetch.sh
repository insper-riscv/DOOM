#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
#
# Baixa a doomgeneric (commit fixado) em doomgeneric/, o FatFs R0.15a (SHA-256
# fixado, forma sdcard_FatFs) em fatfs/, o runtime da plataforma doom (commit
# fixado do Insper-RISC-V) em Insper-RISC-V/ e, se você não indicar as suas
# WADs, a doom1.wad shareware v1.9 em doom1.wad, conferindo o SHA-256 e o SHA-1
# da WAD.
# Precisa de git, curl, unzip e sha256sum no host.
#
# Uso: ./fetch.sh [--wad-dir PASTA]
#   --wad-dir PASTA  usa as WADs que estão em PASTA (doom.wad, doom2.wad,
#                    plutonia.wad, tnt.wad e a pasta do Master Levels, em
#                    qualquer nível até 4 abaixo, sem diferenciar maiúsculas de
#                    minúsculas) no lugar da shareware: não baixa a doom1.wad,
#                    guarda a pasta em .wad-dir e lista as WADs achadas. O
#                    build com MENU=1 (build.sh) lê essa pasta.

set -euo pipefail
cd "$(dirname "$0")"

# Commit da doomgeneric (GPL-2.0) usado na porta.
readonly DG_COMMIT=e257a09527062bfb986b6e5e0780839b6cbd5b71
# Commit do Insper-RISC-V (Apache-2.0) de onde sai o runtime da plataforma.
readonly IR_COMMIT=20e71cca6d3e25d7bbee49ace0a751dbf7ec3cd0
readonly IR_URL=https://github.com/insper-riscv/Insper-RISC-V.git
# SHA-256 e SHA-1 da doom1.wad shareware v1.9, 4196020 bytes.
readonly WAD_SHA256="\
1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771"
readonly WAD_SHA1=5b2e249b9c5133ec987b3ea77596381dc0d6bc1d
readonly WAD_URL="https://raw.githubusercontent.com/Doom-Utils/\
shareware-collection/master/Doom%201.9/doom1.wad"
# FatFs R0.15a (ChaN, licença permissiva de 1 cláusula, ver fatfs/LICENSE.txt).
readonly FATFS_URL="https://elm-chan.org/fsw/ff/arc/ff15a.zip"
readonly FATFS_SHA256="\
74737b1cafa1a67a3f722dd0d1a44767c5b54d37b6300ad3825a904cbe88fc3c"

#######################################
# SHA-256 de referência de uma WAD: as WADs v1.9 da cópia DOS do pacote DOOM +
# DOOM II. Uma WAD de outra edição avisa mas segue.
# Argumentos:
#   Nome da WAD (doom.wad, doom2.wad, plutonia.wad ou tnt.wad).
#######################################
reference_sha256() {
  case "$1" in
    doom.wad)
      echo "6fdf361847b46228cfebd9f3af09cd844282ac75f3edbb61ca4cb27103ce2e7f"
      ;;
    doom2.wad)
      echo "10d67824b11025ddd9198e8cfc87ca335ee6e2d3e63af4180fa9b8a471893255"
      ;;
    plutonia.wad)
      echo "a83b00c636fa3308286e76b1b3153fc14507caf994b0450770421260b08efed8"
      ;;
    tnt.wad)
      echo "c0a9c29d023af2737953663d0e03177d9b7b7b64146c158dcc2a07f9ec18f353"
      ;;
  esac
}

#######################################
# Imprime o uso do script, lido do cabeçalho deste arquivo.
#######################################
usage() {
  sed -n '3,/^$/p' "$0" | sed 's/^# \{0,1\}//'
}

#######################################
# Baixa a doomgeneric no commit fixado e aplica os patches de velocidade.
# O primeiro ajusta os laços de desenho e o noipa nas funções do --wrap, sem
# mudar a imagem (patches/doomgeneric-speed.patch). O segundo tem menos ciclos
# por quadro com imagem idêntica: o jogo desenha direto no DG_ScreenBuffer, sem
# a cópia do I_FinishUpdate, e R_DrawColumn e R_DrawFuzzColumn ficam mais
# curtos (patches/doomgeneric-speed2.patch).
#######################################
fetch_doomgeneric() {
  if [[ ! -d doomgeneric/.git ]]; then
    git clone -q https://github.com/ozkl/doomgeneric.git doomgeneric
  fi
  git -C doomgeneric checkout -q -f "${DG_COMMIT}"
  git -C doomgeneric apply ../patches/doomgeneric-speed.patch
  git -C doomgeneric apply ../patches/doomgeneric-speed2.patch
}

#######################################
# Baixa só a pasta src/cyclone-v/doom/runtime do Insper-RISC-V, de onde o
# build copia o doom_clock.c e lê o memory_map.h.
#######################################
fetch_runtime() {
  if [[ ! -d Insper-RISC-V/.git ]]; then
    git clone -q --filter=blob:none --no-checkout "${IR_URL}" Insper-RISC-V
  fi
  git -C Insper-RISC-V sparse-checkout set --no-cone \
    /src/cyclone-v/doom/runtime
  git -C Insper-RISC-V checkout -q "${IR_COMMIT}"
}

#######################################
# Baixa o FatFs para a forma sdcard_FatFs (SDFS=fatfs no build.sh): o zip da
# distribuição oficial, com o SHA-256 conferido, extraído em fatfs/ sem o
# ffconf.h (o build usa o da porta, port/ffconf.h).
#######################################
fetch_fatfs() {
  if [[ -f fatfs/source/ff.c ]]; then
    return
  fi
  if ! command -v unzip >/dev/null 2>&1; then
    echo "unzip ausente (precisa dele para o FatFs)" >&2
    exit 1
  fi
  rm -rf fatfs fatfs.zip
  curl -fsSL -o fatfs.zip "${FATFS_URL}"
  echo "${FATFS_SHA256}  fatfs.zip" | sha256sum -c -
  mkdir fatfs
  unzip -q fatfs.zip -d fatfs -x 'source/ffconf.h' 'documents/*'
  rm -f fatfs.zip
}

#######################################
# Usa as WADs do usuário: confere que a pasta existe, guarda o caminho em
# .wad-dir e lista o que achou.
# Argumentos:
#   Pasta das WADs.
#######################################
use_user_wads() {
  local wad_dir_abs found=0 name f sum masters
  if [[ ! -d $1 ]]; then
    echo "$1 nao e uma pasta" >&2
    exit 1
  fi
  wad_dir_abs=$(cd "$1" && pwd)
  printf '%s\n' "${wad_dir_abs}" >.wad-dir
  echo "WADs em ${wad_dir_abs} (a doom1.wad shareware nao foi baixada):"
  for name in doom.wad doom2.wad plutonia.wad tnt.wad; do
    f=$(find -L "${wad_dir_abs}" -maxdepth 4 -type f -iname "${name}" \
      | sort | sed -n 1p)
    if [[ -z ${f} ]]; then
      continue
    fi
    found=$((found + 1))
    sum=$(sha256sum "${f}" | cut -d' ' -f1)
    if [[ ${sum} == "$(reference_sha256 "${name}")" ]]; then
      echo "  ${name}: ${f} (SHA-256 confere com a referencia da copia DOS" \
        "v1.9)"
    else
      echo "  ${name}: ${f} (SHA-256 ${sum} difere da referencia da copia" \
        "DOS v1.9: confira a edicao; o gabarito do timedemo pode mudar)"
    fi
  done
  masters=$(find -L "${wad_dir_abs}" -maxdepth 4 -type f -iname '*.wad' \
    -ipath '*master*' | wc -l)
  echo "  Master Levels: ${masters} WADs"
  if ((found == 0)); then
    echo "nenhuma das WADs doom.wad, doom2.wad, plutonia.wad ou tnt.wad" \
      "esta em ${wad_dir_abs}" >&2
    exit 1
  fi
}

#######################################
# Baixa a doom1.wad shareware e confere o SHA-256 e o SHA-1.
#######################################
fetch_shareware() {
  rm -f .wad-dir
  if [[ ! -f doom1.wad ]]; then
    curl -fsSL -o doom1.wad "${WAD_URL}"
  fi
  echo "${WAD_SHA256}  doom1.wad" | sha256sum -c -
  echo "${WAD_SHA1}  doom1.wad" | sha1sum -c -
}

main() {
  local wad_dir_arg=""
  while (($# > 0)); do
    case "$1" in
      --wad-dir)
        if (($# < 2)); then
          echo "--wad-dir pede a pasta das WADs" >&2
          exit 2
        fi
        wad_dir_arg=$2
        shift 2
        ;;
      --wad-dir=*)
        wad_dir_arg=${1#--wad-dir=}
        shift
        ;;
      -h | --help)
        usage
        exit 0
        ;;
      *)
        echo "argumento desconhecido: $1 (use --wad-dir PASTA)" >&2
        exit 2
        ;;
    esac
  done

  fetch_doomgeneric
  fetch_runtime
  fetch_fatfs
  if [[ -n ${wad_dir_arg} ]]; then
    use_user_wads "${wad_dir_arg}"
  else
    fetch_shareware
  fi
}

main "$@"
