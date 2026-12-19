#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
#
# Compila o teste de vídeo e teclado para rv32im, ligado em 0x40000000 (SDRAM),
# e gera out/vp_test.bin para o `riscv-tools load-data`. Rodar no container
# dev_tools com a raiz do repositório montada, por exemplo:
#   docker run --rm -v "$PWD":/w -w /w ghcr.io/insper-riscv/dev_tools:latest \
#     bash scripts/vp_test/build.sh

set -euo pipefail
cd "$(dirname "$0")"

readonly OUT_DIR=out
readonly CC=riscv32-unknown-elf-gcc
readonly FLAGS=(
  -march=rv32im_zicsr_zifencei -mabi=ilp32 -std=gnu23 -O2 -Wall -Wextra
  -Werror -ffreestanding -fno-builtin -fno-tree-loop-distribute-patterns
  -nostdlib -nostartfiles -static -I../../port
)

mkdir -p "${OUT_DIR}"
"${CC}" "${FLAGS[@]}" -T link.ld start.S vp_test.c \
  -Wl,-Map="${OUT_DIR}/vp_test.map" -o "${OUT_DIR}/vp_test.elf"
riscv32-unknown-elf-objcopy -O binary "${OUT_DIR}/vp_test.elf" \
  "${OUT_DIR}/vp_test.bin"
riscv32-unknown-elf-objdump -d "${OUT_DIR}/vp_test.elf" \
  >"${OUT_DIR}/vp_test.dis"
riscv32-unknown-elf-size "${OUT_DIR}/vp_test.elf"
ls -l "${OUT_DIR}/vp_test.bin"
