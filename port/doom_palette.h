/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Palavra de paleta do VIDEO, que depende da largura do canal de cor da placa.
 *
 * Cada entrada da paleta tem 3 x channel_bits bits, com o vermelho no topo, o
 * verde no meio e o azul embaixo (Peripherals docs/pt-br/video/video.md, secoes
 * 4 e 5): RGB444 na DE0-CV (conversor resistivo de 4 bits) e RGB888 na DE2-115
 * (ADV7123 de 8 bits). A largura e lida do registrador de formato em tempo de
 * execucao, entao a mesma imagem serve nas duas placas. So funcoes puras, para
 * o teste no computador (scripts/test_palette.c).
 */

#ifndef DOOM_PALETTE_H
#define DOOM_PALETTE_H

#include <stdint.h>

/* Bits por canal assumidos quando o registrador de formato nao os informa: os
 * da DE0-CV */
#define DOOM_PALETTE_DEFAULT_BITS 4u

/* Maior largura de canal que o VIDEO aceita (3 x 10 bits cabem numa palavra) */
#define DOOM_PALETTE_MAX_BITS 10u

/* Bits por canal do VIDEO: bits 23:16 do registrador de formato (palavra 4) */
static inline uint32_t DoomPaletteChannelBits(uint32_t format) {
    uint32_t bits = (format >> 16) & 0xFFu;

    return (bits >= 1u && bits <= DOOM_PALETTE_MAX_BITS)
               ? bits
               : DOOM_PALETTE_DEFAULT_BITS;
}

/*
 * Leva um canal de 8 bits a `bits` bits (1 a 10): os bits altos ate 8, e acima
 * disso o canal repetido, para o maximo continuar sendo o maximo
 */
static inline uint32_t DoomPaletteChannel(uint32_t value, uint32_t bits) {
    return ((value << 8) | value) >> (16u - bits);
}

/* Entrada da paleta do VIDEO para uma cor de 8 bits por canal */
static inline uint32_t DoomPaletteWord(uint32_t red, uint32_t green,
                                       uint32_t blue, uint32_t bits) {
    return (DoomPaletteChannel(red, bits) << (2u * bits)) |
           (DoomPaletteChannel(green, bits) << bits) |
           DoomPaletteChannel(blue, bits);
}

#endif
