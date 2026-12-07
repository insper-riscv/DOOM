/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Teste no computador da palavra de paleta do VIDEO (port/doom_palette.h):
 *   gcc -std=gnu17 -Wall -Wextra -Werror -Iport scripts/test_palette.c -o
 * test_palette && ./test_palette
 */
#include <stdint.h>
#include <stdio.h>

#include "doom_palette.h"

/* Contador de conferências que falharam. */
static int failures;

/* Compara a palavra obtida com a esperada e conta a falha. */
static void Check(const char* what, uint32_t got, uint32_t want) {
    if (got != want) {
        printf("FALHA %s: 0x%x, esperado 0x%x\n", what, (unsigned)got,
               (unsigned)want);
        failures++;
    }
}

/* Roda os casos de teste e devolve o número de falhas. */
int main(void) {
    /* Registrador de formato: 8 bpp, ampliacao 2, indexado; os bits altos sao
     * os da ampliacao vertical racional */
    Check("formato de 4 bits", DoomPaletteChannelBits(0x01040208u), 4u);
    Check("formato de 8 bits", DoomPaletteChannelBits(0x01080208u), 8u);
    Check("formato com ampliacao racional", DoomPaletteChannelBits(0xB9080208u),
          8u);
    Check("campo zerado", DoomPaletteChannelBits(0u), 4u);
    Check("campo fora da faixa", DoomPaletteChannelBits(0x000B0000u), 4u);

    for (uint32_t v = 0; v < 256u; v++) {
        /* DE0-CV: a mesma palavra RGB444 dos 4 bits altos de cada canal */
        uint32_t r = v;
        uint32_t g = 255u - v;
        uint32_t b = (v * 37u) & 0xFFu;

        Check("RGB444", DoomPaletteWord(r, g, b, 4u),
              ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4));
        /* DE2-115: os 8 bits de cada canal */
        Check("RGB888", DoomPaletteWord(r, g, b, 8u), (r << 16) | (g << 8) | b);
        Check("canal de 1 bit", DoomPaletteChannel(v, 1u), v >> 7);
    }
    Check("branco de 10 bits", DoomPaletteWord(255u, 255u, 255u, 10u),
          0x3FFFFFFFu);
    Check("preto de 10 bits", DoomPaletteWord(0u, 0u, 0u, 10u), 0u);

    if (failures != 0) {
        printf("%d falhas\n", failures);
        return 1;
    }
    printf("paleta: ok\n");
    return 0;
}
