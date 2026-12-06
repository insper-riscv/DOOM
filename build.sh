#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
#
# Compila a doomgeneric para RV32IM (ilp32) e gera $OUT/doom.elf (e, na placa,
# $OUT/doom.bin). Reexecuta no container dev_tools, a menos que já rode nele.
#
# TARGET escolhe o build:
#   spike  (padrão) WAD embutida no ELF, console HTIF, relógio virtual: o D0.
#   layout          mesmo mapa de memória da placa (WAD em WAD_ADDR,
#                   framebuffer em FB_ADDR, bloco de resultado em RESULT_ADDR),
#                   mas console HTIF e relógio virtual: valida no Spike o código
#                   e o mapa da placa.
#   board           o binário da placa: console pela JTAG UART, DG_GetTicksMs do
#                   doom_clock.c da plataforma, sem a WAD (ela vai por
#                   `load-ram --wad`).
#
# Variáveis: TARGET, OPT (padrão -O2), OUT (padrão build, ou build-$TARGET),
# RAM_ORIGIN e RAM_LENGTH (ver port/link.ld), PLATFORM_DIR (pasta da plataforma
# doom, padrão Insper-RISC-V/src/cyclone-v/doom, baixada pelo fetch.sh; tem de
# ficar dentro desta pasta, que o container monta). O mapa da SDRAM está em
# scripts/layout.sh.

set -euo pipefail
cd "$(dirname "$0")"

source scripts/container.sh
run_in_container build.sh "$@"
source scripts/layout.sh

TARGET=${TARGET:-spike}
OPT=${OPT:--O2}
readonly CC=riscv32-unknown-elf-gcc
readonly DG=doomgeneric/doomgeneric
PLATFORM_DIR=${PLATFORM_DIR:-Insper-RISC-V/src/cyclone-v/doom}
readonly RT="${PLATFORM_DIR}/runtime"
read -r -a OPT_FLAGS <<<"${OPT}"

case "${TARGET}" in
  spike)
    OUT=${OUT:-build}
    RAM_LENGTH=${RAM_LENGTH:-0x04000000}
    ;;
  layout | board)
    OUT=${OUT:-build-${TARGET}}
    RAM_LENGTH=${RAM_LENGTH:-${BOARD_RAM_LENGTH}}
    ;;
  *)
    echo "TARGET invalido: ${TARGET} (spike, layout ou board)" >&2
    exit 1
    ;;
esac

# MENU=1: menu de escolha do jogo antes do DOOM (port/doom_menu.c) com várias
# WADs na SDRAM, as suas, de uma pasta (WAD_DIR, ou a que o
# `fetch.sh --wad-dir` guardou), no lugar da doom1.wad shareware.
# scripts/wads.sh junta as WADs em $OUT/wads.bin, escreve a tabela
# $OUT/wad_table.h e o mapa da SDRAM $OUT/wads.env, que passa a valer no lugar
# do padrão do scripts/layout.sh. WAD_SET escolhe os jogos (padrão
# "doom doom2 plutonia master"). Pede VIDEO=1 e INTERACTIVE=1, porque o menu usa
# o vídeo e o teclado e o jogo volta a ele ao reiniciar.
WAD_FILE=doom1.wad
# SD=load (copia o payload do cartão microSD para a SDRAM no início) ou
# SD=demand (lê os blocos do cartão a cada W_ReadLump, pede MENU=1): só no alvo
# board; sem cartão o jogo cai no caminho da JTAG (SD=load) ou avisa
# (SD=demand).
case "${SD:-}" in
  "" | load) ;;
  demand)
    if [[ ${MENU:-0} != 1 ]]; then
      echo "SD=demand pede MENU=1 (o indice do cartao alimenta o menu)" >&2
      exit 1
    fi
    ;;
  *)
    echo "SD invalido: ${SD} (load ou demand)" >&2
    exit 1
    ;;
esac
# SDFS=raw (padrão, sdcard_direct_mapped): o cartão guarda o wads.bin cru,
# gravado pelo scripts/sdwrite.py, e o jogo o lê por setores. SDFS=fatfs
# (sdcard_FatFs): o cartão é um FAT32 comum com os arquivos das WADs (DOOM.WAD,
# DOOM2.WAD, PLUTONIA.WAD, TNT.WAD e a pasta MASTER), lido pelo FatFs (fatfs/,
# baixado pelo fetch.sh): sem wads.sh nem sdwrite.py. Pede SD=demand e MENU=1;
# as WADs ficam só no cartão (como ONDEMAND=1).
SDFS=${SDFS:-raw}
case "${SDFS}" in
  raw) ;;
  fatfs)
    if [[ ${SD:-} != demand || ${MENU:-0} != 1 ]]; then
      echo "SDFS=fatfs pede SD=demand e MENU=1" >&2
      exit 1
    fi
    ONDEMAND=1
    export ONDEMAND
    ;;
  *)
    echo "SDFS invalido: ${SDFS} (raw ou fatfs)" >&2
    exit 1
    ;;
esac
if [[ -n ${SD:-} && ${TARGET} != board ]]; then
  echo "SD=${SD} pede TARGET=board (o periferico SD so existe na placa)" >&2
  exit 1
fi
if [[ ${MENU:-0} == 1 ]]; then
  if [[ ${TARGET} == spike ]]; then
    echo "MENU=1 pede TARGET=layout ou board (o mapa da SDRAM)" >&2
    exit 1
  fi
  if [[ ${VIDEO:-0} != 1 || ${INTERACTIVE:-0} != 1 ]]; then
    echo "MENU=1 pede VIDEO=1 e INTERACTIVE=1" >&2
    exit 1
  fi
  mkdir -p "${OUT}"
  # ONDEMAND=1 (com SD=demand): as WADs ficam só no cartão, todas, sem o limite
  # da SDRAM; wads.sh empacota com os deslocamentos e não há como cair na JTAG.
  # Sem ONDEMAND, o conjunto tem de caber na SDRAM e o fallback vale.
  if [[ ${ONDEMAND:-0} == 1 && ${SD:-} != demand ]]; then
    echo "ONDEMAND=1 pede SD=demand" >&2
    exit 1
  fi
  export ONDEMAND
  if [[ ${SDFS} == fatfs ]]; then
    # Sem WADs no build: o mapa da SDRAM e a tabela vazia vêm do
    # scripts/fatfs_layout.sh, a lista de jogos só do cartão.
    bash scripts/fatfs_layout.sh "${OUT}"
    # shellcheck source=/dev/null
    source "${OUT}/wads.env"
    WAD_FILE=/dev/null
  else
    bash scripts/wads.sh "${OUT}"
    # shellcheck source=/dev/null
    source "${OUT}/wads.env"
    WAD_FILE="${OUT}/wads.bin"
  fi
fi

if [[ ! -f ${DG}/Makefile || ! -e ${WAD_FILE} ]]; then
  echo "doomgeneric/ ou ${WAD_FILE} ausente: rode fetch.sh" >&2
  exit 1
fi
if [[ ${TARGET} == board && ! -f ${RT}/doom_clock.c ]]; then
  echo "${RT}/doom_clock.c ausente: rode fetch.sh (ou defina PLATFORM_DIR)" >&2
  exit 1
fi

mkdir -p "${OUT}/obj"
rm -f "${OUT}"/obj/*.o

# Fontes do jogo: a lista do Makefile da doomgeneric, sem o backend xlib e sem
# o w_file_stdc.c (substituído por port/doom_wad_mem.c).
mapfile -t SRC < <(sed -n 's/^SRC_DOOM = //p' "${DG}/Makefile" | tr ' ' '\n' \
  | grep -v -e doomgeneric_xlib -e w_file_stdc -e '^$' | sed 's/\.o$/.c/')

readonly ARCH=(-march=rv32im_zicsr_zicntr -mabi=ilp32)
DEFS=(-DNORMALUNIX -DLINUX -D_DEFAULT_SOURCE -DDOOMGENERIC_RESX=320
  -DDOOMGENERIC_RESY=200)
# Definições do código da porta que dependem do alvo.
PORT_DEFS=("-DDOOM_RESULT_ADDR=${RESULT_ADDR}")
LINK_DEFS=()
case "${TARGET}" in
  layout | board)
    PORT_DEFS+=("-DDOOM_FB_ADDR=${FB_ADDR}" "-DDOOM_WAD_ADDR=${WAD_ADDR}"
      "-DDOOM_WAD_SIZE=${WAD_SIZE}")
    LINK_DEFS=("-Wl,--defsym=WAD_ADDR=${WAD_ADDR}"
      "-Wl,--defsym=HEAP_START=${HEAP_START}")
    ;;
esac
if [[ ${TARGET} == board ]]; then
  PORT_DEFS+=(-DDOOM_CONSOLE_UART -DDOOM_PLATFORM_CLOCK "-I${RT}")
fi
# Medição de CPI (MEASURE=1, só nos alvos layout e board): instantâneos de cycle
# e instret a cada 100 quadros no bloco de scripts/layout.sh; na placa, também
# os contadores de evento do Zihpm. MEASURE_STOP=N encerra o jogo ao entregar o
# quadro N (o _exit grava o resumo).
if [[ ${MEASURE:-0} == 1 ]]; then
  if [[ ${TARGET} == spike ]]; then
    echo "MEASURE=1 pede TARGET=layout ou board (o mapa da SDRAM)" >&2
    exit 1
  fi
  PORT_DEFS+=(-DDOOM_MEASURE "-DDOOM_MEASURE_ADDR=${MEASURE_ADDR}")
  if [[ ${TARGET} == board ]]; then
    PORT_DEFS+=(-DDOOM_MEASURE_HPM)
  fi
  if [[ -n ${MEASURE_STOP:-} ]]; then
    PORT_DEFS+=("-DDOOM_MEASURE_STOP=${MEASURE_STOP}")
  fi
fi
# Vídeo indexado (VIDEO=1, só nos alvos layout e board): a doomgeneric entrega
# 320x200 bytes de índice e a paleta (CMAP256), sem a conversão para XRGB de 32
# bits. No board, o quadro vai para a janela do VIDEO e o teclado PS/2 é lido do
# KBD (DOOM_VIDEO); no layout (Spike) só ficam o CRC dos índices e as
# estatísticas. VSYNC=0 tira a espera pelo apagamento vertical, VCRC_FRAMES=N
# muda quantos quadros guardam o CRC (padrão 32); com MEASURE=1 os dois valem 0
# (a medição de CPI não pode incluir espera nem CRC), salvo se definidos.
# INTERACTIVE=1: título, menu e jogo (sem -timedemo), com o demo de atração do
# DOOM.
DOOM_SRC_PORT=(doom_platform doom_runtime doom_wad_mem doom_fastmem doom_logo)
if [[ ${VIDEO:-0} == 1 ]]; then
  if [[ ${TARGET} == spike ]]; then
    echo "VIDEO=1 pede TARGET=layout ou board (o mapa da SDRAM)" >&2
    exit 1
  fi
  DEFS+=(-DCMAP256)
  PORT_DEFS+=("-DDOOM_VSTAT_ADDR=${VSTAT_ADDR}")
  DOOM_SRC_PORT+=(doom_kbd doom_video)
  # W A S D movem o jogador (port/doom_kbd.c, __wrap_I_InitInput).
  LINK_DEFS+=("-Wl,--wrap=I_InitInput")
  if [[ ${TARGET} == board ]]; then
    PORT_DEFS+=(-DDOOM_VIDEO)
  fi
  if [[ ${MEASURE:-0} == 1 ]]; then
    VSYNC=${VSYNC:-0}
    VCRC_FRAMES=${VCRC_FRAMES:-0}
  fi
  # PROFILE=1: kciclos e kinstruções por quadro por região na linha [PERFIL] de
  # 5 s (port/doom_video.c).
  if [[ ${PROFILE:-0} == 1 ]]; then
    PORT_DEFS+=(-DDOOM_PROFILE)
    LINK_DEFS+=("-Wl,--wrap=I_FinishUpdate")
  fi
  if [[ ${VSYNC:-1} == 0 ]]; then
    PORT_DEFS+=(-DDOOM_VIDEO_NOVSYNC)
  fi
  if [[ -n ${VCRC_FRAMES:-} ]]; then
    PORT_DEFS+=("-DDOOM_VCRC_FRAMES=${VCRC_FRAMES}u")
  fi
fi
case "${SD:-}" in
  load)
    PORT_DEFS+=(-DDOOM_SD_LOAD)
    DOOM_SRC_PORT+=(doom_sd)
    ;;
  demand)
    PORT_DEFS+=(-DDOOM_SD_DEMAND)
    if [[ ${ONDEMAND:-0} == 1 ]]; then
      PORT_DEFS+=(-DDOOM_SD_ONLY)
    fi
    DOOM_SRC_PORT+=(doom_sd)
    if [[ ${SDFS} == fatfs ]]; then
      PORT_DEFS+=(-DDOOM_SD_FATFS -Ifatfs/source)
      DOOM_SRC_PORT+=(doom_fatfs doom_diskio)
    fi
    ;;
esac
if [[ ${MENU:-0} == 1 ]]; then
  PORT_DEFS+=(-DDOOM_MENU "-I${OUT}")
  # MENU_AUTO=1: sem escolha no menu, abre o primeiro jogo e roda o
  # -timedemo demo1 (medição do fps pelo cartão).
  if [[ ${MENU_AUTO:-0} == 1 ]]; then
    PORT_DEFS+=(-DDOOM_MENU_AUTO "-DDOOM_MENU_AUTO_GAME=${MENU_AUTO_GAME:-0}"
      "-DDOOM_MENU_AUTO_DEMO=\"${MENU_AUTO_DEMO:-demo1}\"")
  fi
  DOOM_SRC_PORT+=(doom_menu)
  # MENU_SCRIPT roda um roteiro de teclas no lugar do teclado (u d l r mudam a
  # escolha, e escolhe, b volta, p guarda a tela) e termina na escolha: só para
  # conferir o menu no Spike (TARGET=layout), com as telas em $OUT/spike.out.
  if [[ -n ${MENU_SCRIPT:-} ]]; then
    PORT_DEFS+=("-DDOOM_MENU_SCRIPT=\"${MENU_SCRIPT}\"" -DDOOM_MENU_DUMP)
    # MENU_STOP=0 segue para o jogo depois da escolha, para ver no Spike o DOOM
    # abrir a WAD escolhida.
    if [[ ${MENU_STOP:-1} != 0 ]]; then
      PORT_DEFS+=(-DDOOM_MENU_STOP)
    fi
  fi
fi
if [[ ${INTERACTIVE:-0} == 1 ]]; then
  # No modo interativo o Quit Game e o fim por erro reiniciam o programa
  # (port/doom_runtime.c), com o .data guardado em DOOM_DATA_BACKUP_ADDR.
  PORT_DEFS+=(-DDOOM_INTERACTIVE
    "-DDOOM_DATA_BACKUP_ADDR=${DATA_BACKUP_ADDR}")
  # IDLE_MS: ms sem evento de teclado até voltar ao título (padrão 900000, 15
  # min; port/doom_video.h).
  if [[ -n ${IDLE_MS:-} ]]; then
    PORT_DEFS+=("-DDOOM_IDLE_RESET_MS=${IDLE_MS}u")
  fi
fi
# HUD=1 desenha FPS e MAX no canto superior direito (port/doom_video.c); padrão
# ligado no modo interativo com vídeo, e desligado nas medições, que não podem
# ter o desenho no quadro nem nas instruções. O HUD escreve direto no
# DG_ScreenBuffer, que é o próprio buffer do jogo (patch i_video.c): sem cópia
# do quadro.
HUD_MODE=${HUD:-${INTERACTIVE:-0}}
if [[ ${VIDEO:-0} == 1 ]]; then
  if [[ ${HUD_MODE} == force ||
    (${HUD_MODE} == 1 && ${MEASURE:-0} != 1) ]]; then
    PORT_DEFS+=(-DDOOM_FPS_HUD)
  fi
fi
# TESTKEYS=1 (só no alvo layout, no Spike): injeta F10 e Y (Quit Game) para
# testar o reinício sem teclado.
if [[ ${TESTKEYS:-0} != 0 ]]; then
  if [[ ${TARGET} != layout || ${VIDEO:-0} != 1 ]]; then
    echo "TESTKEYS pede TARGET=layout e VIDEO=1" >&2
    exit 1
  fi
  PORT_DEFS+=("-DDOOM_TEST_KEYS=${TESTKEYS}")
  LINK_DEFS+=("-Wl,--wrap=G_BuildTiccmd")
fi
# Código da doomgeneric é C89/C99 de terceiros: sem os avisos do projeto.
readonly GAME_FLAGS=(-std=gnu99 -w -fcommon -ffunction-sections)

for f in "${SRC[@]}"; do
  "${CC}" --specs=picolibc.specs "${ARCH[@]}" "${OPT_FLAGS[@]}" \
    "${GAME_FLAGS[@]}" "${DEFS[@]}" -I"${DG}" \
    -c "${DG}/${f}" -o "${OUT}/obj/$(basename "${f%.c}").o"
done

# Código da porta: com os avisos estritos do projeto.
for f in "${DOOM_SRC_PORT[@]}"; do
  "${CC}" --specs=picolibc.specs "${ARCH[@]}" "${OPT_FLAGS[@]}" -std=gnu23 \
    -Wall -Wextra -Werror "${DEFS[@]}" "${PORT_DEFS[@]}" \
    -I"${DG}" -Iport -c "port/${f}.c" -o "${OUT}/obj/${f}.o"
done

# FatFs (SDFS=fatfs): só o ff.c; o ffconf.h é o da porta (port/ffconf.h) e o
# fetch.sh não copia o do FatFs. Código de terceiros: sem os avisos do projeto.
if [[ ${SDFS} == fatfs ]]; then
  if [[ ! -f fatfs/source/ff.c ]]; then
    echo "fatfs/source/ff.c ausente: rode fetch.sh" >&2
    exit 1
  fi
  "${CC}" --specs=picolibc.specs "${ARCH[@]}" "${OPT_FLAGS[@]}" -std=gnu99 -w \
    -ffunction-sections -Iport -Ifatfs/source \
    -c fatfs/source/ff.c -o "${OUT}/obj/ff.o"
fi

# Relógio da plataforma: a fonte é a do repositório Insper-RISC-V, copiada pelo
# build.
if [[ ${TARGET} == board ]]; then
  "${CC}" --specs=picolibc.specs "${ARCH[@]}" "${OPT_FLAGS[@]}" -std=gnu23 \
    -Wall -Wextra -Werror -I"${RT}" \
    -c "${RT}/doom_clock.c" -o "${OUT}/obj/doom_clock.o"
fi

# WAD no ELF, só nos alvos do Spike. No spike, na seção .wad logo depois do
# código; os nomes do arquivo geram os símbolos _binary_doom1_wad_start e
# _binary_doom1_wad_end. No layout, na seção .wadfix, que o linker põe em
# WAD_ADDR (a mesma posição em que a placa a recebe).
case "${TARGET}" in
  spike) WAD_SECTION=.wad ;;
  layout) WAD_SECTION=.wadfix ;;
esac
if [[ ${TARGET} != board ]]; then
  riscv32-unknown-elf-objcopy -I binary -O elf32-littleriscv -B riscv:rv32 \
    --rename-section ".data=${WAD_SECTION},alloc,load,readonly,data,contents" \
    "${WAD_FILE}" "${OUT}/obj/wad.o"
fi

"${CC}" --specs=picolibc.specs "${ARCH[@]}" "${OPT_FLAGS[@]}" -T port/link.ld \
  -Wl,--defsym=RAM_ORIGIN="${RAM_ORIGIN}" \
  -Wl,--defsym=RAM_LENGTH="${RAM_LENGTH}" "${LINK_DEFS[@]}" \
  -Wl,--wrap=M_FileExists -Wl,--wrap=I_Quit -Wl,--gc-sections \
  -Wl,-Map="${OUT}/doom.map" "${OUT}"/obj/*.o -lm -o "${OUT}/doom.elf"

riscv32-unknown-elf-size -A "${OUT}/doom.elf"

# Binário da placa: só o código, as constantes e os dados iniciais, a partir de
# RAM_ORIGIN.
if [[ ${TARGET} == board ]]; then
  riscv32-unknown-elf-objcopy -O binary "${OUT}/doom.elf" "${OUT}/doom.bin"
  ls -l "${OUT}/doom.bin"
fi
