/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Teste no computador do decodificador de scancodes (port/doom_kbd.c, sem
 * DOOM_VIDEO): gcc -std=gnu17 -Wall -Wextra -Werror -DDOOM_KBD_HOST_TEST
 * -Idoomgeneric/doomgeneric -Iport scripts/test_kbd.c port/doom_kbd.c -o
 * test_kbd && ./test_kbd
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "doom_kbd.h"
#include "doomkeys.h"

/* Contador de conferências que falharam. */
static int failures;
/* Valor que o gancho de menu devolve ao decodificador. */
static int menu_active;

/* Gancho que diz ao decodificador se o menu está ativo. */
static int MenuHook(void) { return menu_active; }

/* Entrega n bytes de scancode ao decodificador. */
static void feed(const unsigned char* bytes, unsigned n) {
    for (unsigned i = 0; i < n; i++) {
        DoomKbdFeed(bytes[i]);
    }
}

/* Entrega uma lista de bytes de scancode ao decodificador. */
#define FEED(...)                              \
    feed((const unsigned char[]){__VA_ARGS__}, \
         sizeof((const unsigned char[]){__VA_ARGS__}))

/* Confere o proximo evento da fila */
static void Expect(int pressed, unsigned key, const char* what) {
    int p = -1;
    unsigned char k = 0;

    if (!DoomKbdPop(&p, &k) || p != pressed || k != key) {
        printf("FALHA %s: esperava %s %u, veio %s %u\n", what,
               pressed ? "+" : "-", key,
               p == 1   ? "+"
               : p == 0 ? "-"
                        : "(nada)",
               k);
        failures++;
    }
}

/* Confere que a fila de eventos está vazia. */
static void ExpectEmpty(const char* what) {
    int p;
    unsigned char k;

    if (DoomKbdPop(&p, &k)) {
        printf("FALHA %s: sobrou o evento %d %u\n", what, p, k);
        failures++;
    }
}

/* Roda os casos de teste e devolve o número de falhas. */
int main(void) {
    /* letra: make, repeticao, break */
    FEED(0x1C);
    FEED(0x1C, 0x1C, 0x1C);
    FEED(0xF0, 0x1C);
    Expect(1, 'a', "A make");
    Expect(0, 'a', "A break");
    ExpectEmpty("repeticao");

    /* respostas do teclado */
    FEED(0xFA, 0xAA, 0x00, 0xFE, 0xFF);
    ExpectEmpty("FA AA 00 FE FF");

    /* setas estendidas */
    FEED(0xE0, 0x75, 0xE0, 0x72, 0xE0, 0x6B, 0xE0, 0x74);
    FEED(0xE0, 0xF0, 0x75, 0xE0, 0xF0, 0x72, 0xE0, 0xF0, 0x6B, 0xE0, 0xF0,
         0x74);
    Expect(1, KEY_UPARROW, "cima");
    Expect(1, KEY_DOWNARROW, "baixo");
    Expect(1, KEY_LEFTARROW, "esquerda");
    Expect(1, KEY_RIGHTARROW, "direita");
    Expect(0, KEY_UPARROW, "solta cima");
    Expect(0, KEY_DOWNARROW, "solta baixo");
    Expect(0, KEY_LEFTARROW, "solta esquerda");
    Expect(0, KEY_RIGHTARROW, "solta direita");
    ExpectEmpty("setas");

    /* Shift falso do PrtSc/Insert nao vira Shift: E0 12 E0 75 ... E0 F0 75 E0
     * F0 12 */
    FEED(0xE0, 0x12, 0xE0, 0x75, 0xE0, 0xF0, 0x75, 0xE0, 0xF0, 0x12);
    Expect(1, KEY_UPARROW, "seta com shift falso");
    Expect(0, KEY_UPARROW, "solta seta com shift falso");
    ExpectEmpty("shift falso");

    /* as setas do teclado numerico sem prefixo (Num Lock ligado) nao sao teclas
     * de jogo */
    FEED(0x75, 0xF0, 0x75);
    ExpectEmpty("KP 8");

    /* Ctrl esquerdo e direito: duas teclas fisicas, soltar uma nao solta a
     * outra por engano */
    FEED(0x14, 0xE0, 0x14, 0xF0, 0x14, 0xE0, 0xF0, 0x14);
    Expect(1, ' ', "ctrl esquerdo");
    Expect(1, ' ', "ctrl direito");
    Expect(0, ' ', "solta ctrl esquerdo");
    Expect(0, ' ', "solta ctrl direito");
    ExpectEmpty("ctrl");

    /* Shift, Alt, Espaco, Enter, Esc, Tab, Backspace */
    FEED(0x12, 0x59, 0x11, 0xE0, 0x11, 0x29, 0x5A, 0xE0, 0x5A, 0x76, 0x0D,
         0x66);
    Expect(1, KEY_RSHIFT, "shift esquerdo");
    Expect(1, KEY_RSHIFT, "shift direito");
    Expect(1, KEY_LALT, "alt");
    Expect(1, KEY_LALT, "alt direito");
    Expect(1, ' ', "espaco");
    Expect(1, KEY_ENTER, "enter");
    Expect(1, KEY_ENTER, "enter do teclado numerico");
    Expect(1, KEY_ESCAPE, "esc");
    Expect(1, KEY_TAB, "tab");
    Expect(1, KEY_BACKSPACE, "backspace");
    ExpectEmpty("acoes");
    DoomKbdReset();
    for (int i = 0; i < 10; i++) {
        int p;
        unsigned char k;

        if (!DoomKbdPop(&p, &k) || p != 0) {
            printf("FALHA reset: solta %d ausente\n", i);
            failures++;
        }
    }
    ExpectEmpty("reset");

    /* F1 a F12 */
    static const unsigned char fcodes[12] = {
        0x05, 0x06, 0x04, 0x0C, 0x03, 0x0B, 0x83, 0x0A, 0x01, 0x09, 0x78, 0x07};

    for (unsigned i = 0; i < 12; i++) {
        FEED(fcodes[i], 0xF0, fcodes[i]);
        Expect(1, i < 10 ? KEY_F1 + i : (i == 10 ? KEY_F11 : KEY_F12), "F");
        Expect(0, i < 10 ? KEY_F1 + i : (i == 10 ? KEY_F11 : KEY_F12),
               "F solta");
    }
    ExpectEmpty("F1 a F12");

    /* letras e digitos: todas as 26 letras, 0 a 9, '-', '=', virgula e ponto */
    static const struct {
        unsigned char code;
        unsigned char key;
    } table[] = {
        {0x1C, 'a'},       {0x32, 'b'},        {0x21, 'c'}, {0x23, 'd'},
        {0x24, 'e'},       {0x2B, 'f'},        {0x34, 'g'}, {0x33, 'h'},
        {0x43, 'i'},       {0x3B, 'j'},        {0x42, 'k'}, {0x4B, 'l'},
        {0x3A, 'm'},       {0x31, 'n'},        {0x44, 'o'}, {0x4D, 'p'},
        {0x15, 'q'},       {0x2D, 'r'},        {0x1B, 's'}, {0x2C, 't'},
        {0x3C, 'u'},       {0x2A, 'v'},        {0x1D, 'w'}, {0x22, 'x'},
        {0x35, 'y'},       {0x1A, 'z'},        {0x45, '0'}, {0x16, '1'},
        {0x1E, '2'},       {0x26, '3'},        {0x25, '4'}, {0x2E, '5'},
        {0x36, '6'},       {0x3D, '7'},        {0x3E, '8'}, {0x46, '9'},
        {0x4E, KEY_MINUS}, {0x55, KEY_EQUALS}, {0x41, ','}, {0x49, '.'},
    };

    for (unsigned i = 0; i < sizeof(table) / sizeof(table[0]); i++) {
        FEED(table[i].code, 0xF0, table[i].code);
        Expect(1, table[i].key, "tecla de texto");
        Expect(0, table[i].key, "tecla de texto solta");
    }
    ExpectEmpty("texto");

    /* Pause: E1 14 77 E1 F0 14 F0 77 nao gera tecla e nao suja o estado */
    FEED(0xE1, 0x14, 0x77, 0xE1, 0xF0, 0x14, 0xF0, 0x77);
    FEED(0x1C, 0xF0, 0x1C);
    Expect(1, 'a', "A depois do Pause");
    Expect(0, 'a', "A solta depois do Pause");
    ExpectEmpty("Pause");

    /* solta sem pressionar nao gera evento */
    FEED(0xF0, 0x1C);
    ExpectEmpty("solta sem make");

    /* a fila de software de 64 entradas descarta o excesso e conta */
    for (int i = 0; i < 40; i++) {
        FEED(0x1C, 0xF0, 0x1C);
    }
    int count = 0;
    int p;
    unsigned char k;

    while (DoomKbdPop(&p, &k)) {
        count++;
    }
    if (count != 63 || DoomKbdGetStats()->dropped != 80u - 63u) {
        printf("FALHA fila: %d eventos, %u descartados\n", count,
               DoomKbdGetStats()->dropped);
        failures++;
    }

    /* menu ativo: W S A D e E viram setas e Enter; as outras letras (Y, N, O)
     * ficam */
    menu_active = 1;
    DoomKbdSetMenuHook(MenuHook);
    FEED(0x1D, 0xF0, 0x1D, 0x1B, 0xF0, 0x1B, 0x1C, 0xF0, 0x1C, 0x23, 0xF0, 0x23,
         0x24, 0xF0, 0x24);
    FEED(0x35, 0xF0, 0x35, 0x31, 0xF0, 0x31, 0x44, 0xF0, 0x44);
    static const unsigned char menu_keys[] = {
        KEY_UPARROW, KEY_DOWNARROW, KEY_LEFTARROW, KEY_RIGHTARROW,
        KEY_ENTER,   'y',           'n',           'o'};

    for (unsigned i = 0; i < sizeof(menu_keys); i++) {
        Expect(1, menu_keys[i], "tecla no menu");
        Expect(0, menu_keys[i], "solta no menu");
    }
    ExpectEmpty("menu");

    /* menu ativo: o Espaco confirma como o Enter (0x29 e o make do Espaco) */
    FEED(0x29, 0xF0, 0x29);
    Expect(1, KEY_ENTER, "espaco no menu");
    Expect(0, KEY_ENTER, "solta espaco no menu");
    ExpectEmpty("espaco no menu");

    /* fora do menu, com o gancho instalado, o Enter faz o papel do botao de
     * usar (E) */
    menu_active = 0;
    FEED(0x5A, 0xF0, 0x5A);
    Expect(1, 'e', "enter fora do menu");
    Expect(0, 'e', "solta enter fora do menu");
    ExpectEmpty("enter fora do menu");
    menu_active = 1;

    /* digitacao de texto no menu (nome de save): as letras normais, WASD
     * inclusive */
    menu_active = 0;
    FEED(0x1D, 0xF0, 0x1D, 0x1C, 0xF0, 0x1C, 0x1B, 0xF0, 0x1B, 0x23, 0xF0, 0x23,
         0x24, 0xF0, 0x24);
    static const unsigned char text_keys[] = {'w', 'a', 's', 'd', 'e'};

    for (unsigned i = 0; i < sizeof(text_keys); i++) {
        Expect(1, text_keys[i], "letra no texto");
        Expect(0, text_keys[i], "solta no texto");
    }
    ExpectEmpty("texto do save");

    /* o menu abre com a tecla pressionada: a soltura entrega a tecla do make,
     * nada fica preso */
    FEED(0x1D);
    menu_active = 1;
    FEED(0xF0, 0x1D);
    Expect(1, 'w', "w pressionada no jogo");
    Expect(0, 'w', "w solta com o menu aberto");
    FEED(0x1D);
    menu_active = 0;
    FEED(0xF0, 0x1D);
    Expect(1, KEY_UPARROW, "w pressionada no menu");
    Expect(0, KEY_UPARROW, "w solta com o menu fechado");
    ExpectEmpty("troca de contexto");
    DoomKbdSetMenuHook(NULL);

    /* registro de eventos */
    char log[64];

    DoomKbdTakeLog(log, sizeof(log));
    FEED(0xE0, 0x75, 0xE0, 0xF0, 0x75);
    uint32_t lost = DoomKbdTakeLog(log, sizeof(log));
    if (strcmp(log, "+75e -75e ") != 0 || lost != 0u) {
        printf("FALHA log: \"%s\"\n", log);
        failures++;
    }
    while (DoomKbdPop(&p, &k)) {
    }

    if (failures == 0) {
        printf("test_kbd: tudo certo (%u bytes, %u pressionadas, %u soltas)\n",
               DoomKbdGetStats()->bytes, DoomKbdGetStats()->pressed,
               DoomKbdGetStats()->released);
        return 0;
    }
    return 1;
}
