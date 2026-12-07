#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
#
# Benchmark do DOOM na DE0-CV: roda demos de vários jogos pelo cartão SD e mede
# os ciclos por quadro, pela janela de 100 quadros e quadro a quadro. Mexe na
# placa (reprograma a FPGA e escreve na SDRAM).
#
# Variáveis obrigatórias:
#   INSPER_RISCV  raiz de um clone do Insper-RISC-V (o riscv-tools usa como
#                 --root)
#   TOOLS         clone do Tools (o riscv-tools e o poke.py rodam com
#                 `uv run --project $TOOLS`)
#   SOF           .sof do SoC DOOM a 100 MHz (a plataforma doom do
#                 Insper-RISC-V)
#   LOAD_FLASH    load_flash_nohold.py (carrega o doom.bin na janela de
#                 instruções da SDRAM)
#   WAD_DIR       pasta com as WADs (as mesmas de fetch.sh --wad-dir)
# Variáveis opcionais:
#   CABLE         cabo JTAG (RISCV_TOOLS_CABLE e o -c do quartus_pgm); padrão o
#                 primeiro
#   WAD_SET       jogos do menu (padrão "doom doom2 plutonia tnt master");
#                 precisa casar com o cartão
#   DEMOS         lista "jogo:demo:nome:hud" separada por espaços; jogo é o
#                 índice no menu (0 Ultimate DOOM, 1 DOOM II, 2 Plutonia,
#                 3 TNT), demo é demo1 a demo3, hud é 0 ou force (padrão: as 6
#                 medidas da tabela de docs/pt-br/BENCHMARK.md)
#   STOP          quadro em que o jogo encerra (padrão 330)
#   MAX_WAIT      máximo de esperas de 30 s por medida (padrão 16)
#   SDFS          raw (padrão) ou fatfs, igual ao cartão que está na placa
#   OUT_DIR       onde ficam os dumps e o relatório (padrão
#                 build-bench/resultado)

set -euo pipefail
cd "$(dirname "$0")/../.."

: "${INSPER_RISCV:?defina INSPER_RISCV}" "${TOOLS:?defina TOOLS}"
: "${SOF:?defina SOF}" "${LOAD_FLASH:?defina LOAD_FLASH}"
: "${WAD_DIR:?defina WAD_DIR}"
CABLE=${CABLE:-}
WAD_SET=${WAD_SET:-doom doom2 plutonia tnt master}
STOP=${STOP:-330}
MAX_WAIT=${MAX_WAIT:-16}
SDFS=${SDFS:-raw}
OUT_DIR=${OUT_DIR:-build-bench/resultado}
DEMOS=${DEMOS:-"0:demo1:ultimate_demo1:0 1:demo1:doom2_demo1:0 \
1:demo2:doom2_demo2:0 1:demo2:doom2_demo2_hud:force 1:demo3:doom2_demo3:0 \
2:demo1:plutonia_demo1:0 3:demo1:tnt_demo1:0"}
HERE=$(pwd)
readonly HERE
readonly RT=(uv run --project "${TOOLS}" riscv-tools --root "${INSPER_RISCV}"
  --config src/cyclone-v/doom/config.yaml)
readonly PY=(uv run --project "${TOOLS}" python)
if [[ -n ${CABLE} ]]; then
  export RISCV_TOOLS_CABLE="${CABLE}"
fi
PGM_CABLE=${CABLE:-1}
mkdir -p "${OUT_DIR}"

# Endereços da SDRAM (scripts/layout.sh e scripts/wads.sh): palavra do dump-ram
# = endereço / 4.
readonly MEASURE_WORD=$((0x43780000 / 4))    # Bloco de medição (instantâneos).
readonly FRAME_WORD=$((MEASURE_WORD + 2048)) # Ciclos de cada quadro.
readonly RESULT_WORD=$((0x43BFF000 / 4))     # Bloco de resultado.

#######################################
# Imprime N zeros separados por espaço.
# Argumentos:
#   Quantidade de zeros.
# Saída:
#   Os zeros no stdout.
#######################################
zeros() {
  local i
  local out=0
  for ((i = 1; i < $1; i++)); do
    out+=" 0"
  done
  echo "${out}"
}

#######################################
# Programa a FPGA com o .sof do SoC DOOM.
# Globais:
#   PGM_CABLE, SOF
#######################################
program_fpga() {
  quartus_pgm -c "${PGM_CABLE}" -m jtag -o "p;${SOF}" >/dev/null
}

#######################################
# Mede uma demo: compila a imagem, grava na placa, espera o resultado e gera
# o relatório.
# Argumentos:
#   Entrada "jogo:demo:nome:hud" de DEMOS.
#######################################
measure_demo() {
  local cfg=$1
  local game=${cfg%%:*}
  local rest=${cfg#*:}
  local demo=${rest%%:*}
  rest=${rest#*:}
  local name=${rest%%:*}
  local hud=${rest#*:}
  echo "=== ${name}"

  # Imagem de medição: sem menu manual, o jogo escolhido roda o demo até o
  # quadro STOP e para.
  rm -rf build-bench/img
  OUT=build-bench/img TARGET=board OPT="-O3 -funroll-loops -flto" HUD="${hud}" \
    SDFS="${SDFS}" WAD_DIR="${WAD_DIR}" WAD_SET="${WAD_SET}" \
    PLATFORM_DIR=platform_doom MENU=1 MENU_AUTO=1 MENU_AUTO_GAME="${game}" \
    MENU_AUTO_DEMO="${demo}" MEASURE=1 MEASURE_STOP="${STOP}" VIDEO=1 \
    INTERACTIVE=1 SD=demand ONDEMAND=1 \
    bash build.sh >"${OUT_DIR}/${name}.build.log" 2>&1

  # A SDRAM guarda a execução anterior: zera os blocos antes de gravar.
  local poke="${HERE}/scripts/benchmark/poke.py"
  local zeros_measure zeros_result
  zeros_measure=$(zeros 3100)
  zeros_result=$(zeros 16)
  read -r -a zeros_measure <<<"${zeros_measure}"
  read -r -a zeros_result <<<"${zeros_result}"
  (cd "${INSPER_RISCV}" \
    && "${PY[@]}" "${poke}" 0x43780000 "${zeros_measure[@]}" >/dev/null)
  (cd "${INSPER_RISCV}" \
    && "${PY[@]}" "${poke}" 0x43BFF000 "${zeros_result[@]}" >/dev/null)
  program_fpga
  (cd "${INSPER_RISCV}" \
    && "${PY[@]}" "${LOAD_FLASH}" "${HERE}/build-bench/img/doom.bin") | tail -1
  program_fpga

  # Espera o bloco de resultado ganhar a magia SERD (o jogo chegou ao quadro
  # STOP).
  local i
  for ((i = 0; i < MAX_WAIT; i++)); do
    sleep 30
    "${RT[@]}" dump-ram "${OUT_DIR}/${name}.res.mif" \
      --start-word "${RESULT_WORD}" --words 16 >/dev/null
    if grep -q "53455244;" "${OUT_DIR}/${name}.res.mif"; then
      break
    fi
  done
  "${RT[@]}" dump-ram "${OUT_DIR}/${name}.meas.mif" \
    --start-word "${MEASURE_WORD}" --words 1040 >/dev/null
  "${RT[@]}" dump-ram "${OUT_DIR}/${name}.frm.mif" \
    --start-word "${FRAME_WORD}" --words 1024 >/dev/null
  "${PY[@]}" -I scripts/benchmark/analyze.py "${OUT_DIR}/${name}.meas.mif" \
    "${OUT_DIR}/${name}.frm.mif" "${OUT_DIR}/${name}.res.mif" \
    | tee "${OUT_DIR}/${name}.txt"
}

main() {
  local cfg
  for cfg in ${DEMOS}; do
    measure_demo "${cfg}"
  done
  echo "Relatorios em ${OUT_DIR}/*.txt"
}

main "$@"
