/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Teste no computador da palavra de paleta do VIDEO (port/doom_palette.h):
 *   gcc -std=gnu17 -Wall -Wextra -Werror -Iport scripts/test_palette.c -o test_palette && ./test_palette
 */
#include <stdint.h>
#include <stdio.h>

#include "doom_palette.h"

static int failures;

static void check(const char *what, uint32_t got, uint32_t want)
{
    if (got != want)
    {
        printf("FALHA %s: 0x%x, esperado 0x%x\n", what, (unsigned)got, (unsigned)want);
        failures++;
    }
}

int main(void)
{
    /* Registrador de formato: 8 bpp, ampliacao 2, indexado; os bits altos sao os da ampliacao vertical racional */
    check("formato de 4 bits", doom_palette_channel_bits(0x01040208u), 4u);
    check("formato de 8 bits", doom_palette_channel_bits(0x01080208u), 8u);
    check("formato com ampliacao racional", doom_palette_channel_bits(0xB9080208u), 8u);
    check("campo zerado", doom_palette_channel_bits(0u), 4u);
    check("campo fora da faixa", doom_palette_channel_bits(0x000B0000u), 4u);

    for (uint32_t v = 0; v < 256u; v++)
    {
        /* DE0-CV: a mesma palavra RGB444 dos 4 bits altos de cada canal */
        uint32_t r = v;
        uint32_t g = 255u - v;
        uint32_t b = (v * 37u) & 0xFFu;

        check("RGB444", doom_palette_word(r, g, b, 4u), ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4));
        /* DE2-115: os 8 bits de cada canal */
        check("RGB888", doom_palette_word(r, g, b, 8u), (r << 16) | (g << 8) | b);
        check("canal de 1 bit", doom_palette_channel(v, 1u), v >> 7);
    }
    check("branco de 10 bits", doom_palette_word(255u, 255u, 255u, 10u), 0x3FFFFFFFu);
    check("preto de 10 bits", doom_palette_word(0u, 0u, 0u, 10u), 0u);

    if (failures != 0)
    {
        printf("%d falhas\n", failures);
        return 1;
    }
    printf("paleta: ok\n");
    return 0;
}
