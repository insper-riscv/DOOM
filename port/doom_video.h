/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Saida de video indexada (VIDEO da plataforma doom) e estatisticas de
 * execucao.
 *
 * Existe so no build com framebuffer indexado (CMAP256, VIDEO=1 no build.py): o
 * DOOM ja entrega 320x200 bytes de indice (DG_ScreenBuffer) e a paleta
 * (colors[], palette_changed). Com DOOM_VIDEO (placa) o quadro vai para a
 * janela do VIDEO; sem ele (Spike, alvo layout) so ficam as estatisticas e o
 * CRC-32 dos quadros, para comparar com a placa.
 */

#ifndef DOOM_VIDEO_H
#define DOOM_VIDEO_H

#include <stdint.h>

/* Quadros cujo CRC-32 de indices e da paleta vao para o bloco de estatisticas
 * (1 a N) */
#ifndef DOOM_VCRC_FRAMES
/* Número de quadros que guardam o CRC dos índices. */
#define DOOM_VCRC_FRAMES 32u
#endif

/* Tempo sem nenhum evento de teclado depois do qual o jogo volta ao titulo
 * (modo interativo), em ms: 15 min */
#ifndef DOOM_IDLE_RESET_MS
/* Inatividade, em ms, até o jogo voltar ao título. */
#define DOOM_IDLE_RESET_MS (15u * 60u * 1000u)
#endif

/* Reinicia o programa por inatividade (port/doom_runtime.c, so
 * DOOM_INTERACTIVE) */
void DoomRestartIdle(uint32_t idle_ms);

/* Intervalo entre as linhas de acompanhamento na JTAG UART, em ms */
#define DOOM_REPORT_MS 5000u

/*
 * Bloco de estatisticas na SDRAM (DOOM_VSTAT_ADDR, -D do build,
 * scripts/layout.sh), na ultima pagina que a cache ignora, para o `dump-data`
 * ler sem a UART. Palavras de 32 bits: cabecalho de 16 e, a partir da palavra
 * 16, o par (CRC-32 dos 64000 indices, CRC-32 da paleta de 256 entradas RGB444)
 * de cada quadro 1 a DOOM_VCRC_FRAMES.
 */
#define DOOM_VSTAT_MAGIC 0x41545356u /* bytes "VSTA" */

enum DoomVstatWord {
    kDoomVstMagic = 0,
    kDoomVstFrames = 1,   /* quadros entregues */
    kDoomVstPalettes = 2, /* vezes que a paleta foi escrita no VIDEO */
    kDoomVstPressed = 3,  /* eventos de tecla pressionada */
    kDoomVstReleased = 4, /* eventos de tecla solta */
    kDoomVstKbdLost = 5,  /* estouros e erros do KBD */
    kDoomVstMs = 6,       /* DG_GetTicksMs do ultimo quadro */
    kDoomVstFpsX100 = 7,  /* fps da ultima janela de 5 s, vezes 100 */
    kDoomVstCaptured = 8, /* quantos quadros ja tem CRC */
    kDoomVstHeadWords = 16
};

/*
 * Mostra uma tela de 320x200 indices (alinhada a 4 bytes) com a paleta dada, e
 * liga a exibicao. A paleta sao 256 cores de 8 bits por canal, em bytes R, G, B
 * (o formato do lump PLAYPAL), levadas a largura de canal do VIDEO. E o que o
 * menu de escolha do jogo (doom_menu.c) usa antes de o DOOM desenhar o primeiro
 * quadro.
 */
void DoomVideoPresent(const uint8_t* indices, const uint8_t* palette_rgb);

/*
 * Guarda a tela do menu para conferencia no Spike (DOOM_MENU_DUMP): imprime os
 * indices e a paleta no console, que scripts/menu_png.py converte em PNG. Sem
 * DOOM_MENU_DUMP nao faz nada.
 */
void DoomVideoSnapshot(const uint8_t* indices, const uint16_t* palette12);

/* Chamada por DG_DrawFrame com o numero do quadro (1, 2, ...): apresenta e
 * atualiza as estatisticas */
void DoomVideoFrame(uint32_t frame);

#endif
