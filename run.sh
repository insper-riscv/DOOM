#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
#
# Roda $OUT/doom.elf no Spike (rv32im, sem A, sem C, sem F), salva a saída em
# $OUT/spike.out e confere o CRC-32 do último quadro contra o gabarito.
# Reexecuta no container dev_tools, a menos que já rode nele.
#
# Variáveis: TARGET (spike, o padrão, ou layout; o board não roda no Spike, que
# não tem a JTAG UART), OUT (padrão build, ou build-$TARGET), RAM_ORIGIN e
# RAM_LENGTH (a memória do Spike).
# Termina com erro se o CRC-32 diferir do gabarito.

set -euo pipefail
cd "$(dirname "$0")"

source scripts/container.sh
run_in_container run.sh "$@"
source scripts/layout.sh

TARGET=${TARGET:-spike}
case "${TARGET}" in
  spike)
    OUT=${OUT:-build}
    # Memória de instruções ampliada, para o código e a WAD embutida; a de
    # dados tem o tamanho que o build.py liga.
    INSTR_LENGTH=0x4FF000
    RAM_LENGTH=${RAM_LENGTH:-0x04000000}
    ;;
  layout)
    OUT=${OUT:-build-layout}
    INSTR_LENGTH=0x3FF000
    RAM_LENGTH=${RAM_LENGTH:-0x3C00000}
    ;;
  *)
    echo "TARGET ${TARGET} nao roda no Spike (use spike ou layout)" >&2
    exit 1
    ;;
esac
# CRC-32 do último quadro do -timedemo demo1 (320x200 XRGB de 32 bits).
EXPECTED_CRC32=${EXPECTED_CRC32:-67371a4f}

spike --disable-dtb --isa=rv32im_zicsr_zicntr \
  -m"0x1000:${INSTR_LENGTH},${RAM_ORIGIN}:${RAM_LENGTH}" "${OUT}/doom.elf" \
  >"${OUT}/spike.out" 2>"${OUT}/spike.err" || echo "spike rc=$?"
tail -n 3 "${OUT}/spike.out"
tail -n 5 "${OUT}/spike.err"

if grep -q "frame_crc32=${EXPECTED_CRC32}\$" "${OUT}/spike.out"; then
  echo "CRC-32 confere com o gabarito: ${EXPECTED_CRC32}"
else
  echo "CRC-32 diferente do gabarito ${EXPECTED_CRC32}" >&2
  exit 1
fi
