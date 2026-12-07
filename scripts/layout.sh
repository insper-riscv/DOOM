#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Biblioteca incluida (com ".") por run.sh e lida pelo build.py e pelo image.py, que levam so as linhas NOME=valor
# (com readonly ou export na frente, ou ${NOME:-padrao}); nao e executada sozinha.
# Fonte unica do mapa da SDRAM da plataforma doom que a porta usa. Todos os enderecos
# sao de byte, na SDRAM (a RAM: base 0x40000000, 60 MiB; os 4 MiB do topo do chip sao a FLASH das instrucoes, ligada
# a partir de 0x1000, port/link.ld). Ver docs/pt-br/PLACA.md.
#
#   0x40000000  imagem (codigo, constantes, dados): cabe em ate 1 MiB com o bss
#   0x40100000  WAD (4.196.020 B), carregada por `load-ram --wad`
#   0x40580000  framebuffer 320x200 XRGB de 32 bits (256.000 B), fixo para o dump-ram
#   0x405C0000  inicio do heap (a zona do jogo, 6 MB, sai daqui)
#   0x43BEF000  base da pilha (64 KiB abaixo do topo livre)
#   0x43BFF000  bloco de resultado (64 B) na ultima pagina da SDRAM, a que a cache ignora
#   0x43BD0000  janela scratch de 64 KiB da cache de dados (so com FB_SCRATCH=1: o quadro indexado de 64.000 B fica
#               ali, dentro da cache, e nao na SDRAM); termina em 0x43BE0000, antes da pilha e do resultado

RAM_ORIGIN=${RAM_ORIGIN:-0x40000000}
WAD_ADDR=0x40100000
WAD_SIZE=4196020
FB_ADDR=0x40580000
FB_BYTES=256000
# Base da janela scratch da plataforma (scratch_base no platform.yaml), usada no lugar de FB_ADDR com FB_SCRATCH=1;
# 64 KiB (scratch_kib: 64), base multipla do tamanho (regra do dcache.vhd)
FB_SCRATCH_ADDR=0x43BD0000
FB_SCRATCH_BYTES=65536
FB_INDEXED_BYTES=64000
HEAP_START=0x405C0000
RESULT_ADDR=0x43BFF000
# Bloco de medicao de CPI (MEASURE=1 no build.py): 64 B de cabecalho e 64 instantaneos de 64 B,
# de 0x43000000 a 0x43001040 (SDRAM comum, atras da cache de dados de escrita direta; cabe os 64 instantaneos)
MEASURE_ADDR=0x43000000
# Bloco de estatisticas do video indexado (VIDEO=1): 16 palavras de cabecalho e, de 0x43BFF140, o par
# (CRC dos indices, CRC da paleta) dos primeiros quadros; 0x43BFF100 a 0x43BFF240 (port/doom_video.h), na
# ultima pagina, acima do resultado (0x43BFF000, 64 B) e abaixo do stdout da plataforma (0x43BFFBE0)
VSTAT_ADDR=0x43BFF100
# Copia do .data (cerca de 60 KB) que o modo interativo restaura ao reiniciar o programa; SDRAM livre, longe do
# heap (que cresce de HEAP_START) e da pilha (que desce de 0x43BFF000)
DATA_BACKUP_ADDR=0x43800000
# Termina onde comeca a ultima pagina da RAM (0x43BFF000): o topo da pilha
BOARD_RAM_LENGTH=0x3BFF000
