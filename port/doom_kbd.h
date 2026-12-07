/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Teclado PS/2 (periferico KBD da plataforma doom): decodificador do conjunto 2
 * de scancodes para as teclas do doomkeys.h e fila de eventos.
 *
 * O decodificador (DoomKbdFeed) nao toca o hardware, e por isso roda no
 * computador em scripts/test_kbd.c. A leitura do KBD (DoomKbdPoll) existe so
 * quando o build define DOOM_VIDEO (placa).
 */

#ifndef DOOM_KBD_H
#define DOOM_KBD_H

#include <stdint.h>

/* Estatisticas do teclado desde o inicio */
struct DoomKbdStats {
    uint32_t bytes;     /* bytes lidos do KBD */
    uint32_t pressed;   /* eventos de tecla pressionada entregues ao jogo */
    uint32_t released;  /* eventos de tecla solta entregues ao jogo */
    uint32_t overflows; /* estouros da fila de 16 bytes do KBD */
    uint32_t errors;    /* erros de quadro ou paridade */
    uint32_t dropped;   /* eventos descartados porque a fila de software estava
                           cheia */
};

/* Entrega ao decodificador um byte do teclado (conjunto 2) */
void DoomKbdFeed(uint8_t byte);

/* Funcao que diz se o menu navega por W S A D e E (devolve diferente de zero);
 * NULL desliga */
void DoomKbdSetMenuHook(int (*hook)(void));

/* Solta todas as teclas pressionadas e zera o decodificador (apos um byte
 * perdido) */
void DoomKbdReset(void);

/* Retira o evento mais antigo da fila: 1 com *pressed e *key preenchidos, ou 0
 * se vazia */
int DoomKbdPop(int* pressed, unsigned char* key);

/* Le o KBD ate esvaziar a fila de hardware (no-op sem DOOM_VIDEO) */
void DoomKbdPoll(void);

/* Estatisticas (leitura) */
const struct DoomKbdStats* DoomKbdGetStats(void);

/*
 * Copia para buf (de size bytes, com o terminador) o registro dos eventos
 * entregues desde a ultima chamada, como "+75e -75e +29" (+ pressionada, -
 * solta, codigo do conjunto 2 em hex, "e" se estendido), e o zera. Devolve a
 * quantidade de eventos que nao couberam.
 */
uint32_t DoomKbdTakeLog(char* buf, uint32_t size);

#endif
