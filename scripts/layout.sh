#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
#
# Biblioteca incluída (com `source`) por build.py, run.sh e image.py; não é
# executada sozinha. Fonte única do mapa da SDRAM da plataforma doom que a porta
# usa. Todos os endereços são de byte, na SDRAM (a memória de dados: base
# 0x40000000, até 0x43BFF000, o topo livre; os 4 MiB do topo do chip são a
# memória de instruções, ligada a partir de 0x1000, port/link.ld). Ver docs/pt-br/PLACA.md.
#
#   0x40000000  imagem (código, constantes, dados): cabe em até 1 MiB com o bss
#   0x40100000  WAD (4.196.020 B), carregada por `load-data --wad`
#   0x40580000  framebuffer 320x200 XRGB de 32 bits (256.000 B), fixo para o
#               dump-data
#   0x405C0000  início do heap (a zona do jogo, 7 MB, sai daqui)
#   0x43BEF000  base da pilha (64 KiB abaixo do topo livre)
#   0x43BFF000  bloco de resultado (64 B) na última página da SDRAM, a que a
#               cache ignora
#   0x43BD0000  janela scratch de 64 KiB da cache de dados (só com
#               FB_SCRATCH=1: o quadro indexado de 64.000 B fica ali, dentro
#               da cache, e não na SDRAM); termina em 0x43BE0000, antes da
#               pilha e do resultado

# Os valores são exportados porque os scripts que incluem esta biblioteca os
# leem, e o wads.env (menu, FatFs) pode substituí-los.
export RAM_ORIGIN=${RAM_ORIGIN:-0x40000000}
export WAD_ADDR=0x40100000
export WAD_SIZE=4196020
export FB_ADDR=0x40580000
export FB_BYTES=256000
# Base da janela scratch da plataforma (scratch_base no platform.yaml), usada
# no lugar de FB_ADDR com FB_SCRATCH=1; 64 KiB (scratch_kib: 64), base
# múltipla do tamanho (regra do dcache.vhd).
export FB_SCRATCH_ADDR=0x43BD0000
export FB_SCRATCH_BYTES=65536
export FB_INDEXED_BYTES=64000
export HEAP_START=0x405C0000
export RESULT_ADDR=0x43BFF000
# Bloco de medição de CPI (MEASURE=1 no build.py): 64 B de cabeçalho e 64
# instantâneos de 64 B, de 0x43000000 a 0x43001040 (SDRAM comum, atrás da cache
# de dados de escrita direta; cabem os 64 instantâneos).
export MEASURE_ADDR=0x43000000
# Bloco de estatísticas do vídeo indexado (VIDEO=1): 16 palavras de cabeçalho
# e, de 0x43BFF140, o par (CRC dos índices, CRC da paleta) dos primeiros
# quadros; 0x43BFF100 a 0x43BFF240 (port/doom_video.h), na última página, acima
# do resultado (0x43BFF000, 64 B) e abaixo do stdout da plataforma (0x43BFFBE0).
export VSTAT_ADDR=0x43BFF100
# Cópia do .data (cerca de 60 KB) que o modo interativo restaura ao reiniciar o
# programa; SDRAM livre, longe do heap (que cresce de HEAP_START) e da pilha
# (que desce de 0x43BFF000).
export DATA_BACKUP_ADDR=0x43800000
# Termina onde começa a última página da memória de dados (0x43BFF000): o topo da pilha.
export BOARD_RAM_LENGTH=0x3BFF000
