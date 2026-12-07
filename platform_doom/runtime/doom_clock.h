/* doom_clock.h -- o relógio em milissegundos da porta do DOOM (doomgeneric).
 *
 * A porta pede só uma função de tempo, DG_GetTicksMs, e a consulta por polling.
 * O relógio sai do CSR `time` do Zicntr, que a plataforma espelha do mtime do
 * CLINT (platform.yaml, `interrupts.mtime_hz`).
 */

#ifndef DOOM_CLOCK_H
#define DOOM_CLOCK_H

#include <stdint.h>

/* O estado do relógio entre duas leituras: o contador `time` da última leitura,
 * os ticks que ainda não completam um milissegundo e os milissegundos contados
 * desde a primeira leitura. */
typedef struct {
    bool started;
    uint32_t last_ticks;
    uint32_t sub_ms_ticks;
    uint32_t ms;
} DoomClock;

/* Avança o relógio até o valor `ticks` do contador e devolve os milissegundos
 * contados desde a primeira chamada (zero nela). Usa só os 32 bits baixos do
 * contador: o relógio perde tempo se duas chamadas ficarem mais de 2^32 ticks
 * afastadas (71,6 minutos a 1 MHz). Não faz divisão de 64 bits nem a instrução
 * `div`. */
uint32_t DoomClockAdvance(DoomClock* clock, uint32_t ticks);

/* Lê os 32 bits baixos do CSR `time`. */
uint32_t DoomClockReadTicks(void);

/* A função de tempo da doomgeneric: milissegundos desde a primeira chamada. O
 * símbolo do linker é DG_GetTicksMs, que a doomgeneric chama; o rótulo __asm__
 * (extensão do GCC, sem equivalente na norma) o mantém e dá ao identificador C
 * o nome do guia. */
uint32_t DgGetTicksMs(void) __asm__("DG_GetTicksMs");

#endif
