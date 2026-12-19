/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Estatisticas da camada de plataforma, usadas pelo runtime ao encerrar, e o
 * layout do bloco de resultado que o hospedeiro le com o `dump-data`.
 */

#ifndef DOOM_PLATFORM_H
#define DOOM_PLATFORM_H

#include <stdint.h>

/* Contador de instrucoes retiradas (CSR instret) */
uint64_t DoomReadInstret(void);

/* Contador de ciclos (CSR cycle) */
uint64_t DoomReadCycle(void);

/* Quadros entregues por DG_DrawFrame */
uint32_t DoomFramesDrawn(void);

/* instret no primeiro DG_DrawFrame */
uint64_t DoomInstretFirstFrame(void);

/* instret no ultimo DG_DrawFrame */
uint64_t DoomInstretLastFrame(void);

/* CRC-32 do ultimo framebuffer 320x200 XRGB */
uint32_t DoomFrameCrc32(void);

/*
 * Bloco de resultado: 16 palavras de 32 bits a partir de DOOM_RESULT_ADDR (-D
 * do build, scripts/layout.sh), na ultima pagina da SDRAM. O jogo zera a magia
 * ao iniciar e a grava por ultimo ao terminar o timedemo; o hospedeiro so
 * confia nos campos quando a magia vale DOOM_RESULT_MAGIC.
 */
#define DOOM_RESULT_MAGIC 0x53455244u /* bytes "DRES" */

enum DoomResultWord {
    kDoomResMagic = 0, /* DOOM_RESULT_MAGIC quando o bloco esta completo */
    kDoomResExit = 1,  /* codigo de saida do jogo (-1 no fim do timedemo) */
    kDoomResCrc32 =
        2, /* CRC-32 (IEEE) do framebuffer 320x200 XRGB de 32 bits */
    kDoomResFrames = 3, /* quadros entregues */
    kDoomResInstretLo = 4,
    kDoomResInstretHi = 5,
    kDoomResPerFrame = 6, /* instrucoes por quadro (media) */
    kDoomResFbAddr = 7,   /* endereco do framebuffer */
    kDoomResMs = 8,       /* milissegundos do DG_GetTicksMs ao terminar */
    kDoomResCycleLo = 9,
    kDoomResCycleHi = 10,
    kDoomResWords = 16
};

/*
 * Medicao de CPI por janelas de quadros (DOOM_MEASURE, desligado por padrao). A
 * cada DOOM_MEAS_STEP quadros entregues, DG_DrawFrame grava um instantaneo dos
 * contadores (cycle, instret e, na placa com Zihpm, os nove contadores de
 * eventos) no bloco que comeca em DOOM_MEASURE_ADDR (-D do build,
 * scripts/layout.sh), na ultima pagina da SDRAM. O hospedeiro le o bloco com o
 * `dump-data` e scripts/measure_report.py calcula os deltas entre instantaneos
 * consecutivos. O cabecalho tem 16 palavras; cada instantaneo, 16.
 *
 *   cabecalho: magia, quantidade de instantaneos, passo (quadros), numero de
 * contadores de evento, e os nove codigos de evento configurados (palavras 4 a
 * 12) instantaneo: quadro, cycle lo, cycle hi, instret lo, instret hi, nove
 * contadores de evento (32 bits baixos), uma palavra de enchimento
 */
#define DOOM_MEAS_MAGIC 0x5341454Du /* bytes "MEAS" */
#define DOOM_MEAS_STEP 100u         /* quadros entre instantaneos */
#define DOOM_MEAS_MAX 64u           /* instantaneos que cabem no bloco */
#define DOOM_MEAS_HPM 9u /* contadores de evento lidos (indices 3 a 11) */
#define DOOM_MEAS_SNAP_WORDS 16u
/* Palavras do cabeçalho do bloco de medição. */
#define DOOM_MEAS_HEAD_WORDS 16u
/* Deslocamento do primeiro instantâneo de quadro no bloco de medição. */
#define DOOM_MEAS_FRAME_OFF \
    2048u /* palavra do bloco onde comecam os ciclos de cada quadro */
#define DOOM_MEAS_FRAME_MAX \
    1024u /* quadros registrados, um por palavra (32 bits baixos do delta) */

enum DoomMeasHeadWord {
    kDoomMeasHMagic = 0,
    kDoomMeasHCount = 1,
    kDoomMeasHStep = 2,
    kDoomMeasHNhpm = 3,
    kDoomMeasHEvents = 4 /* nove palavras, de 4 a 12 */
};

enum DoomMeasSnapWord {
    kDoomMeasSFrame = 0,
    kDoomMeasSCycLo = 1,
    kDoomMeasSCycHi = 2,
    kDoomMeasSInsLo = 3,
    kDoomMeasSInsHi = 4,
    kDoomMeasSHpm = 5 /* nove palavras, de 5 a 13 */
};

/* Configura os contadores de evento e zera mcountinhibit (no-op sem
 * DOOM_MEASURE_HPM) */
void DoomMeasureInit(void);

/* Grava um instantaneo se o quadro entregue e multiplo do passo (no-op sem
 * DOOM_MEASURE) */
void DoomMeasureSnapshot(uint32_t frames_drawn);

#endif
