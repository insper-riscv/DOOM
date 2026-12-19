/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Camada de plataforma da doomgeneric: as cinco funcoes DG_*.
 *
 * Versao de referencia para o Spike, sem tela nem teclado. Cada funcao e o
 * ponto onde a placa liga o seu hardware depois:
 *  - DG_Init e DG_SleepMs: nada a fazer no Spike;
 *  - DG_GetTicksMs: le o CSR `time` (Zicntr); na placa o divisor do tick fixa
 *    DOOM_TIME_TICKS_PER_MS;
 *  - DG_GetKey: sem teclado; o teclado PS/2 (scancodes set 2) entra aqui e
 *    devolve pressed e o codigo da tecla do DOOM;
 *  - DG_DrawFrame: conta os quadros e deixa o buffer para a conversao de
 *    formato (doom_frame_convert), o ponto unico onde o framebuffer da placa
 *    (direto 3 x bits por canal ou indexado de 8 bits com paleta) sera gerado.
 */

#include "doom_platform.h"

#include <stdint.h>
#include <stdio.h>

#include "doomgeneric.h"
#ifdef DOOM_MENU
#include "doom_menu.h"
#include "doomkeys.h"

/* Substituto de I_Quit (port/doom_runtime.c): volta ao menu de escolha. O
 * rótulo __asm__ (extensão do GCC, sem equivalente na norma) mantém o símbolo
 * __wrap_I_Quit. */
void WrapIQuit(void) __asm__("__wrap_I_Quit");
#endif
#ifdef DOOM_TEST_KEYS
#include "d_event.h"
#include "d_ticcmd.h"
#include "doomkeys.h"
#include "doomstat.h"

/* Tics em que o G_BuildTiccmd montou cada comando (teste do mapa de teclas no
 * Spike, TESTKEYS) */
static uint32_t test_fwd_tics;
/* Tics em que o comando de recuo foi montado. */
static uint32_t test_back_tics;
/* Tics em que o comando de deslize à direita foi montado. */
static uint32_t test_right_tics;
/* Tics em que o comando de deslize à esquerda foi montado. */
static uint32_t test_left_tics;
/* Tics em que o comando de giro foi montado. */
static uint32_t test_turn_tics;
/* Tics em que o comando de usar foi montado. */
static uint32_t test_use_tics;
/* Tics em que o comando de atirar foi montado. */
static uint32_t test_fire_tics;

/* G_BuildTiccmd original, que o ld --wrap deixa em __real_G_BuildTiccmd; o
 * rótulo __asm__ (extensão do GCC, sem equivalente na norma) mantém esse
 * símbolo. */
extern void RealGBuildTiccmd(ticcmd_t* cmd) __asm__("__real_G_BuildTiccmd");

/* Substituto de G_BuildTiccmd pelo ld --wrap, que o linker resolve pelo símbolo
 * __wrap_G_BuildTiccmd (rótulo __asm__, extensão do GCC sem equivalente na
 * norma). */
void WrapGBuildTiccmd(ticcmd_t* cmd) __asm__("__wrap_G_BuildTiccmd");

/* Chama o original e conta os tics de cada movimento, para o teste de teclas.
 */
void WrapGBuildTiccmd(ticcmd_t* cmd) {
    RealGBuildTiccmd(cmd);
    test_fwd_tics += cmd->forwardmove > 0;
    test_back_tics += cmd->forwardmove < 0;
    test_right_tics += cmd->sidemove > 0;
    test_left_tics += cmd->sidemove < 0;
    test_turn_tics += cmd->angleturn > 0;
    test_use_tics += (cmd->buttons & BT_USE) != 0;
    test_fire_tics += (cmd->buttons & BT_ATTACK) != 0;
}
#endif
#ifdef CMAP256
#include "doom_kbd.h"
#include "doom_video.h"
#endif

/*
 * Ticks do CSR `time` por milissegundo. O `time` do Spike avanca 1 tick a
 * cada 100 instrucoes (mtime = instret / 100), entao 1000 ticks por ms
 * equivalem a um Core de 100 MHz com 1 instrucao por ciclo. Com o divisor
 * de 10 MHz que o Spike anuncia, o jogo esperaria 1 milhao de instrucoes por
 * milissegundo nas esperas de tempo (melt, DG_SleepMs) e o -timedemo nao
 * terminaria em tempo util.
 */
#ifndef DOOM_TIME_TICKS_PER_MS
/* Ticks do CSR time por milissegundo, quando o relógio usa esse CSR. */
#define DOOM_TIME_TICKS_PER_MS 1000u
#endif

/* Quadros entregues por DG_DrawFrame */
static uint32_t frames_drawn;

/* Contador de instrucoes no primeiro e no ultimo quadro, para instrucoes por
 * quadro */
static uint64_t instret_first_frame;
/* Contador de instruções ao fim do último quadro entregue. */
static uint64_t instret_last_frame;

/* Le o CSR instret (64 bits) com a releitura do hi que o RV32 exige */
uint64_t DoomReadInstret(void) {
    uint32_t hi, lo, hi2;

    do {
        __asm__ volatile("rdinstreth %0" : "=r"(hi));
        __asm__ volatile("rdinstret %0" : "=r"(lo));
        __asm__ volatile("rdinstreth %0" : "=r"(hi2));
    } while (hi != hi2);
    return ((uint64_t)hi << 32) | lo;
}

/* Le o CSR cycle (64 bits) com a releitura do hi que o RV32 exige */
uint64_t DoomReadCycle(void) {
    uint32_t hi, lo, hi2;

    do {
        __asm__ volatile("rdcycleh %0" : "=r"(hi));
        __asm__ volatile("rdcycle %0" : "=r"(lo));
        __asm__ volatile("rdcycleh %0" : "=r"(hi2));
    } while (hi != hi2);
    return ((uint64_t)hi << 32) | lo;
}

#ifdef DOOM_MEASURE

/* Bloco de medicao na SDRAM (doom_platform.h), lido pelo dump-data */
#define MEAS ((volatile uint32_t*)(uintptr_t)DOOM_MEASURE_ADDR)

#ifdef DOOM_MEASURE_HPM

/* Codigos de evento do Zihpm (Core/src/Zicsr/csr_event_consts.vhd), um por
 * contador de indice 3 a 11: 1 parada de mul/div, 2 espera pela memoria de
 * dados externa, 3 desvio tomado, 4 acesso desalinhado, 5 falha da cache de
 * instrucoes, 6 falha da cache de dados, 7 espera pela memoria de instrucoes,
 * 8 parada por dependencia de load, 9 operacao fundida */
static const uint8_t kMeasEvents[DOOM_MEAS_HPM] = {1, 2, 3, 4, 5, 6, 7, 8, 9};

/* Escreve o seletor de evento mhpmeventN (CSR 0x320 + N) */
#define HPM_EVENT_WRITE(csr, code) \
    __asm__ volatile("csrw " #csr ", %0" ::"r"(code))

/* Le o contador hpmcounterN (CSR 0xC00 + N), so os 32 bits baixos; k e o indice
 * menos 3 */
static uint32_t MeasHpmRead(uint32_t k) {
    uint32_t v = 0;

    switch (k) {
        case 0:
            __asm__ volatile("csrr %0, 0xC03" : "=r"(v));
            break;
        case 1:
            __asm__ volatile("csrr %0, 0xC04" : "=r"(v));
            break;
        case 2:
            __asm__ volatile("csrr %0, 0xC05" : "=r"(v));
            break;
        case 3:
            __asm__ volatile("csrr %0, 0xC06" : "=r"(v));
            break;
        case 4:
            __asm__ volatile("csrr %0, 0xC07" : "=r"(v));
            break;
        case 5:
            __asm__ volatile("csrr %0, 0xC08" : "=r"(v));
            break;
        case 6:
            __asm__ volatile("csrr %0, 0xC09" : "=r"(v));
            break;
        case 7:
            __asm__ volatile("csrr %0, 0xC0A" : "=r"(v));
            break;
        default:
            __asm__ volatile("csrr %0, 0xC0B" : "=r"(v));
            break;
    }
    return v;
}

#endif /* DOOM_MEASURE_HPM */

/* Zera os contadores de medição e liga os de evento do Zihpm. */
void DoomMeasureInit(void) {
    MEAS[kDoomMeasHMagic] = 0;
    MEAS[kDoomMeasHCount] = 0;
    MEAS[kDoomMeasHStep] = DOOM_MEAS_STEP;
#ifdef DOOM_MEASURE_HPM
    MEAS[kDoomMeasHNhpm] = DOOM_MEAS_HPM;
    /* mcountinhibit = 0: todos os contadores contam; depois o evento de cada um
     */
    __asm__ volatile("csrw 0x320, zero");
    HPM_EVENT_WRITE(0x323, kMeasEvents[0]);
    HPM_EVENT_WRITE(0x324, kMeasEvents[1]);
    HPM_EVENT_WRITE(0x325, kMeasEvents[2]);
    HPM_EVENT_WRITE(0x326, kMeasEvents[3]);
    HPM_EVENT_WRITE(0x327, kMeasEvents[4]);
    HPM_EVENT_WRITE(0x328, kMeasEvents[5]);
    HPM_EVENT_WRITE(0x329, kMeasEvents[6]);
    HPM_EVENT_WRITE(0x32A, kMeasEvents[7]);
    HPM_EVENT_WRITE(0x32B, kMeasEvents[8]);
    for (uint32_t k = 0; k < DOOM_MEAS_HPM; k++) {
        MEAS[kDoomMeasHEvents + k] = kMeasEvents[k];
    }
#else
    MEAS[kDoomMeasHNhpm] = 0;
#endif
    /* instantaneo de partida (quadro 0): da a janela 0 a 100 */
    DoomMeasureSnapshot(0);
}

/* Parte baixa do contador de ciclos no instantâneo anterior. */
static uint32_t meas_last_lo;

/* Grava no bloco de medição os contadores do quadro atual. */
void DoomMeasureSnapshot(uint32_t frames) {
    /* Ciclos de cada quadro, para achar o quadro mais lento (o que causa o lag)
     */
    uint32_t now_lo = (uint32_t)DoomReadCycle();

    if (frames >= 1u && frames <= DOOM_MEAS_FRAME_MAX) {
        MEAS[DOOM_MEAS_FRAME_OFF + frames - 1u] = now_lo - meas_last_lo;
    }
    meas_last_lo = now_lo;
    if (frames % DOOM_MEAS_STEP != 0) {
        return;
    }

    uint32_t idx = MEAS[kDoomMeasHCount];

    if (idx >= DOOM_MEAS_MAX) {
        return;
    }

    volatile uint32_t* s =
        MEAS + DOOM_MEAS_HEAD_WORDS + idx * DOOM_MEAS_SNAP_WORDS;
    uint64_t cyc = DoomReadCycle();
    uint64_t ins = DoomReadInstret();

    s[kDoomMeasSFrame] = frames;
    s[kDoomMeasSCycLo] = (uint32_t)cyc;
    s[kDoomMeasSCycHi] = (uint32_t)(cyc >> 32);
    s[kDoomMeasSInsLo] = (uint32_t)ins;
    s[kDoomMeasSInsHi] = (uint32_t)(ins >> 32);
#ifdef DOOM_MEASURE_HPM
    for (uint32_t k = 0; k < DOOM_MEAS_HPM; k++) {
        s[kDoomMeasSHpm + k] = MeasHpmRead(k);
    }
#endif
    __sync_synchronize();
    MEAS[kDoomMeasHCount] = idx + 1u;
    MEAS[kDoomMeasHMagic] = DOOM_MEAS_MAGIC;
}

#else

/* Sem DOOM_MEASURE: a medição não faz nada. */
void DoomMeasureInit(void) {}

/* Sem DOOM_MEASURE: o instantâneo não faz nada. */
void DoomMeasureSnapshot(uint32_t frames) { (void)frames; }

#endif /* DOOM_MEASURE */

#ifdef DOOM_USE_TIME_CSR
/* Le o CSR time (64 bits) com a releitura do hi que o RV32 exige */
static uint64_t read_time(void) {
    uint32_t hi, lo, hi2;

    do {
        __asm__ volatile("rdtimeh %0" : "=r"(hi));
        __asm__ volatile("rdtime %0" : "=r"(lo));
        __asm__ volatile("rdtimeh %0" : "=r"(hi2));
    } while (hi != hi2);
    return ((uint64_t)hi << 32) | lo;
}
#endif

/* Inicialização da doomgeneric: aponta o buffer de vídeo para a SDRAM fixa. */
void DG_Init(void) {
#ifdef DOOM_FB_ADDR
    /*
     * Framebuffer num endereco fixo da SDRAM (scripts/layout.sh): o `dump-data`
     * o le sem precisar do ponteiro do malloc. A doomgeneric ja alocou o dela
     * antes de chamar DG_Init; aquela area fica sem uso.
     */
    DG_ScreenBuffer = (pixel_t*)(uintptr_t)DOOM_FB_ADDR;
#endif
}

/* Espera ms milissegundos pelo relógio do jogo. */
void DG_SleepMs(uint32_t ms) {
    /* Espera ocupada pelo relogio; no -timedemo o jogo quase nao chama isto */
    uint32_t start = DG_GetTicksMs();

    while ((uint32_t)(DG_GetTicksMs() - start) < ms) {
    }
}

#ifndef DOOM_PLATFORM_CLOCK
/*
 * Na placa (DOOM_PLATFORM_CLOCK) esta funcao vem de runtime/doom_clock.c da
 * plataforma doom, copiado pelo build; aqui fica so a dos alvos do Spike.
 */
uint32_t DG_GetTicksMs(void) {
#ifdef DOOM_USE_TIME_CSR
    return (uint32_t)(read_time() / DOOM_TIME_TICKS_PER_MS);
#else
    /* Relogio virtual do Spike: 100000 instrucoes por ms (Core de 100 MHz, 1
     * IPC) */
    return (uint32_t)(DoomReadInstret() / 100000u);
#endif
}
#endif

/* Entrega à doomgeneric o próximo evento de tecla, se houver. */
int DG_GetKey(int* pressed, unsigned char* key) {
#ifdef DOOM_VIDEO
    /* Teclado PS/2 do KBD: le os bytes pendentes e entrega um evento da fila
     * por chamada */
    DoomKbdPoll();
#ifdef DOOM_MENU
    {
        /* Comando do computador pelo JTAG (caixa de teclas, palavra 3): 'q'
         * volta ao menu como o Quit Game; 'x' entrega F10 e Y ao jogo, uma
         * tecla por chamada (aperta e solta cada uma). */
        static int seq;
        static const unsigned char quit_keys[4] = {KEY_F10, KEY_F10, 'y', 'y'};
        volatile uint32_t* box =
            (volatile uint32_t*)(uintptr_t)DOOM_MENU_KEYBOX_ADDR;
        uint32_t cmd = box[3];

        if (seq == 0 && cmd == 'q') {
            box[3] = 0u;
            WrapIQuit();
        }
        if (seq == 0 && cmd == 'x') {
            box[3] = 0u;
            seq = 1;
        }
        if (seq != 0) {
            *pressed = (seq == 1 || seq == 3);
            *key = quit_keys[seq - 1];
            seq = (seq == 4) ? 0 : seq + 1;
            return 1;
        }
    }
#endif
    return DoomKbdPop(pressed, key);
#elif defined(DOOM_TEST_KEYS)
    /*
     * Teste no Spike: bytes de scancode (conjunto 2) entregues ao decodificador
     * nos quadros indicados, como se viessem do KBD. TESTKEYS=1: Quit Game (F10
     * e Y). TESTKEYS=2: novo jogo pelo menu (Esc, Enter, Enter), depois W, D,
     * seta esquerda e E, cada uma segurada por 40 quadros.
     */
    static const struct {
        uint32_t frame;
        uint8_t bytes[3];
        uint8_t count;
    } script[] = {
#if DOOM_TEST_KEYS == 1
        {600u, {0x09}, 1},
        {610u, {0xF0, 0x09}, 2},
        {700u, {0x35}, 1},
        {710u, {0xF0, 0x35}, 2},
#elif DOOM_TEST_KEYS == 3
        /* Inatividade: Esc abre o menu e, mais tarde, uma tecla no meio da
           espera recomeca a contagem */
        {300u, {0x76}, 1},
        {305u, {0xF0, 0x76}, 2},
        {900u, {0x4D}, 1},
        {905u, {0xF0, 0x4D}, 2},
#else
        /* Esc abre o menu; no menu E confirma, S desce e W sobe (New Game,
           episodio, dificuldade) */
        {300u, {0x76}, 1},
        {305u, {0xF0, 0x76}, 2},
        {330u, {0x24}, 1},
        {335u, {0xF0, 0x24}, 2},
        {360u, {0x24}, 1},
        {365u, {0xF0, 0x24}, 2},
        {375u, {0x1B}, 1},
        {378u, {0xF0, 0x1B}, 2},
        {382u, {0x1D}, 1},
        {385u, {0xF0, 0x1D}, 2},
        {390u, {0x24}, 1},
        {395u, {0xF0, 0x24}, 2},
        {700u, {0x1D}, 1},
        {740u, {0xF0, 0x1D}, 2}, /* W: frente */
        {780u, {0x23}, 1},
        {820u, {0xF0, 0x23}, 2}, /* D: desliza para a direita */
        {860u, {0xE0, 0x6B}, 2},
        {900u, {0xE0, 0xF0, 0x6B}, 3}, /* seta esquerda: gira */
        {940u, {0x24}, 1},
        {980u, {0xF0, 0x24}, 2}, /* E: usar */
        {1020u, {0x29}, 1},
        {1060u, {0xF0, 0x29}, 2}, /* Espaco: atirar */
        {1100u, {0x14}, 1},
        {1140u, {0xF0, 0x14}, 2}, /* Ctrl: atirar */
#endif
    };
    static unsigned pos;

    while (pos < sizeof(script) / sizeof(script[0]) &&
           frames_drawn >= script[pos].frame) {
        printf("[TEST] teclas no quadro %lu, relogio %lu ms\n",
               (unsigned long)frames_drawn, (unsigned long)DG_GetTicksMs());
        for (unsigned i = 0; i < script[pos].count; i++) {
            DoomKbdFeed(script[pos].bytes[i]);
        }
        pos++;
    }
    return DoomKbdPop(pressed, key);
#else
    /* Sem teclado: nenhum evento pendente */
    (void)pressed;
    (void)key;
    return 0;
#endif
}

/* O título da janela não se aplica à placa e é ignorado. */
void DG_SetWindowTitle(const char* title) { (void)title; }

__attribute__((noipa)) void DG_DrawFrame(void) {
    /* Instantaneo dos contadores, antes de qualquer outro trabalho desta
     * chamada */
    DoomMeasureSnapshot(frames_drawn + 1u);
#ifdef DOOM_MEASURE_STOP
    /* Janela pedida concluida: encerra (o _exit grava o resumo e fica
     * repetindo-o) */
    if (frames_drawn + 1u == DOOM_MEASURE_STOP) {
        extern void _exit(int);
        _exit(0);
    }
#endif
    if (frames_drawn == 0) {
        instret_first_frame = DoomReadInstret();
    }
    instret_last_frame = DoomReadInstret();
    frames_drawn++;
#ifdef CMAP256
    /* Quadro indexado: paleta e indices para o VIDEO (placa), CRC-32 dos
     * primeiros quadros e fps */
    DoomVideoFrame(frames_drawn);
#ifdef DOOM_TEST_KEYS
    if (frames_drawn >= 660u && frames_drawn % 40u == 0u) {
        printf(
            "[TEST] f=%lu gs=%d demo=%d tics: frente=%lu tras=%lu direita=%lu "
            "esquerda=%lu giro_esq=%lu usar=%lu atirar=%lu\n",
            (unsigned long)frames_drawn, (int)gamestate, (int)demoplayback,
            (unsigned long)test_fwd_tics, (unsigned long)test_back_tics,
            (unsigned long)test_right_tics, (unsigned long)test_left_tics,
            (unsigned long)test_turn_tics, (unsigned long)test_use_tics,
            (unsigned long)test_fire_tics);
    }
#endif
#else
    /* Progresso a cada 100 quadros, para acompanhar a execucao longa no Spike
     */
    if (frames_drawn % 100u == 0) {
        printf("frame %lu instret %llu\n", (unsigned long)frames_drawn,
               (unsigned long long)instret_last_frame);
    }
#endif
}

/* Número de quadros entregues até agora. */
uint32_t DoomFramesDrawn(void) { return frames_drawn; }

/* Contador de instruções no primeiro quadro entregue. */
uint64_t DoomInstretFirstFrame(void) { return instret_first_frame; }

/* Contador de instruções no último quadro entregue. */
uint64_t DoomInstretLastFrame(void) { return instret_last_frame; }

/*
 * Ponto unico de conversao do framebuffer. Hoje devolve o CRC-32 (IEEE) dos
 * bytes do buffer 320x200 XRGB de 32 bits, que e o gabarito do D1. A placa
 * troca o corpo por uma conversao para o formato escolhido (DD2).
 */
uint32_t DoomFrameCrc32(void) {
    const uint8_t* p = (const uint8_t*)DG_ScreenBuffer;
    size_t n = (size_t)DOOMGENERIC_RESX * DOOMGENERIC_RESY * sizeof(pixel_t);
    uint32_t crc = 0xFFFFFFFFu;

    for (size_t i = 0; i < n; i++) {
        crc ^= p[i];
        for (int b = 0; b < 8; b++) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return ~crc;
}
