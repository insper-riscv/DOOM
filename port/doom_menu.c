/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Menu de escolha do jogo, no estilo do DOOM (ver doom_menu.h).
 *
 * Tudo que aparece na tela vem da primeira IWAD do menu: o fundo (TITLEPIC,
 * escurecido por um mapa do COLORMAP), a caveira que pisca (M_SKULL1 e
 * M_SKULL2), a fonte pequena (STCFN033 a STCFN095) e a paleta (PLAYPAL). A
 * fonte da WAD e avermelhada: o item escolhido sai como ela e o resto sai em
 * cinza, trocando cada cor da fonte pela cor acinzentada de brilho parecido da
 * paleta (e mais escura nos textos de apoio). A tela e montada num buffer de
 * 320x200 indices e entregue ao VIDEO por DoomVideoPresent.
 *
 * Teclas: setas ou W e S movem, A e D mudam de coluna no Master Levels, Enter,
 * E ou espaco escolhem, Esc ou Backspace voltam.
 */

#include "doom_menu.h"

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "doom_kbd.h"
#include "doomgeneric.h"
#include "doomkeys.h"
#if defined(DOOM_SD_LOAD) || defined(DOOM_SD_DEMAND)
#include "doom_sd.h"
#endif
#include "doom_logo.h"
#include "doom_video.h"
#include "doom_wad_src.h"
#include "wad_table.h"

/* Largura da tela do menu, em pixels. */
#define SCREEN_W 320
#define SCREEN_H 200

/* Mapas do COLORMAP: 0 e a luz cheia e 31 a mais escura */
#define MAP_BACKGROUND 8
/* Mapa do COLORMAP do painel. */
#define MAP_PANEL 14

/* Primeira e ultima letras da fonte (STCFN033 e STCFN095, de ! a _) */
#define FONT_FIRST 33
/* Última letra da fonte. */
#define FONT_LAST 95

/* Largura do espaco e espacamento entre linhas da fonte pequena */
#define SPACE_WIDTH 4
/* Espaçamento entre linhas da fonte pequena. */
#define LINE_HEIGHT 8

/* Metade do periodo do piscar da caveira, em ms */
#define SKULL_BLINK_MS 250u

/* Linhas por coluna da lista do Master Levels */
#define MASTER_ROWS 10

/* Tela do menu, um byte de índice por pixel. */
static uint8_t screen[SCREEN_W * SCREEN_H] __attribute__((aligned(4)));
/* A PLAYPAL em 8 bits por canal, que vai ao VIDEO, e em RGB444, do logo e das
 * telas guardadas */
static uint8_t palette_rgb[256 * 3];
/* Paleta do menu em 12 bits por cor. */
static uint16_t palette12[256];

/* Lumps usados, achados no diretorio da WAD */
static const uint8_t* wad_base;
/* Lump PLAYPAL da WAD do menu. */
static const uint8_t* lump_playpal;
/* Lump COLORMAP da WAD do menu. */
static const uint8_t* lump_colormap;
/* Lump da tela de título da WAD do menu. */
static const uint8_t* lump_title;
/* Lump do logo da WAD do menu. */
static const uint8_t* lump_logo;
/* Lump da textura de fundo da WAD do menu. */
static const uint8_t* lump_flat;
/* Lumps dos dois quadros da caveira. */
static const uint8_t* lump_skull[2];
/* Lumps das letras da fonte pequena. */
static const uint8_t* glyph[FONT_LAST + 1];

/* Troca de cores da fonte: cinza para os itens, cinza escuro para os textos de
 * apoio (o item escolhido usa a fonte) */
static uint8_t map_gray[256];
/* Mapa de cores do texto apagado. */
static uint8_t map_dim[256];

/* Le um inteiro de 16 bits sem sinal, em little endian, de qualquer endereco */
static uint32_t Rd16(const uint8_t* p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8);
}

/* Le um inteiro de 16 bits com sinal */
static int Rd16s(const uint8_t* p) {
    uint32_t v = Rd16(p);

    return (v & 0x8000u) != 0u ? (int)v - 0x10000 : (int)v;
}

/* Le um inteiro de 32 bits, em little endian, de qualquer endereco */
static uint32_t Rd32(const uint8_t* p) { return Rd16(p) | (Rd16(p + 2) << 16); }

#ifdef DOOM_SD_DEMAND
/*
 * Com as WADs no cartao (modo sob demanda) nao ha imagem na SDRAM: o diretorio
 * da WAD do menu e lido do cartao para menu_dir, e cada lump que o menu usa
 * (paleta, mapa de cores, titulo, caveiras e fonte, uns 90 KB) e lido uma vez
 * para a arena menu_arena; os ponteiros do menu apontam para dentro dela, como
 * apontavam para a imagem.
 */
#define MENU_DIR_MAX 4096u
/* Tamanho da arena que guarda os lumps lidos do cartão. */
#define MENU_ARENA_BYTES (160u * 1024u)
/* Setor inicial da WAD cujos lumps estão carregados. */
static uint32_t menu_wad_sector;
/* Número de lumps do diretório carregado. */
static uint32_t menu_lumps;
/* Bytes usados da arena. */
static uint32_t menu_arena_used;
/* Diretório da WAD lido do cartão. */
static uint8_t menu_dir[MENU_DIR_MAX * 16u] __attribute__((aligned(4)));
/* Arena dos lumps lidos do cartão. */
static uint8_t menu_arena[MENU_ARENA_BYTES] __attribute__((aligned(4)));

/* Le o cabecalho e o diretorio da WAD que comeca em `sector`; 1 se deu certo */
static int CardWadOpen(uint32_t sector) {
    uint8_t head[12];

    menu_wad_sector = sector;
    menu_arena_used = 0;
    menu_lumps = 0;
    if (DoomWadRead(sector, 0, head, sizeof(head)) != sizeof(head)) {
        return 0;
    }
    menu_lumps = Rd32(head + 4);
    if (menu_lumps == 0u || menu_lumps > MENU_DIR_MAX ||
        DoomWadRead(sector, Rd32(head + 8), menu_dir, menu_lumps * 16u) !=
            menu_lumps * 16u) {
        menu_lumps = 0;
        return 0;
    }
    return 1;
}

/* Acha o lump no diretorio lido, le seu conteudo para a arena e devolve o
 * ponteiro; NULL se falta ou nao cabe */
static const uint8_t* FindLumpCard(const char* name) {
    for (uint32_t i = 0; i < menu_lumps; i++) {
        const uint8_t* entry = menu_dir + 16u * i;

        if (strncmp((const char*)(entry + 8), name, 8) == 0) {
            uint32_t size = Rd32(entry + 4);
            uint8_t* at = menu_arena + menu_arena_used;

            if (size > MENU_ARENA_BYTES - menu_arena_used ||
                DoomWadRead(menu_wad_sector, Rd32(entry), at, size) != size) {
                return NULL;
            }
            menu_arena_used = (menu_arena_used + size + 3u) & ~3u;
            return at;
        }
    }
    return NULL;
}
#endif /* DOOM_SD_DEMAND */

/* Acha um lump pelo nome no diretorio da WAD; NULL se nao existe */
static const uint8_t* FindLump(const char* name) {
#ifdef DOOM_SD_DEMAND
    if (DoomSdWadsOnCard()) {
        return FindLumpCard(name);
    }
#endif
    uint32_t count = Rd32(wad_base + 4);
    const uint8_t* dir = wad_base + Rd32(wad_base + 8);

    for (uint32_t i = 0; i < count; i++) {
        const uint8_t* entry = dir + 16u * i;

        if (strncmp((const char*)(entry + 8), name, 8) == 0) {
            return wad_base + Rd32(entry);
        }
    }
    return NULL;
}

/* Brilho de uma cor da PLAYPAL, de 0 a 765 */
static int Luma(int index) {
    return (int)lump_playpal[3 * index] + (int)lump_playpal[3 * index + 1] +
           (int)lump_playpal[3 * index + 2];
}

/* A cor da paleta e acinzentada: os tres canais quase iguais */
static int IsGrayish(int index) {
    int r = lump_playpal[3 * index];
    int g = lump_playpal[3 * index + 1];
    int b = lump_playpal[3 * index + 2];
    int d1 = r > g ? r - g : g - r;
    int d2 = g > b ? g - b : b - g;

    return d1 < 10 && d2 < 10;
}

/* A cor acinzentada da paleta cujo brilho esta mais perto de `target` */
static uint8_t NearestGray(int target) {
    int best = 0;
    int best_diff = 100000;

    for (int j = 0; j < 256; j++) {
        if (IsGrayish(j)) {
            int diff = Luma(j) - target;

            diff = diff < 0 ? -diff : diff;
            if (diff < best_diff) {
                best_diff = diff;
                best = j;
            }
        }
    }
    return (uint8_t)best;
}

/* Prepara as trocas de cor, a paleta do VIDEO e os ponteiros dos lumps; devolve
 * 0 se faltar algum lump */
static int AssetsInit(const struct DoomWadEntry* wad) {
    char name[9];

#ifdef DOOM_SD_DEMAND
    if (DoomSdWadsOnCard()) {
        if (!CardWadOpen(wad->addr)) {
            return 0;
        }
    } else
#endif
    {
        wad_base = (const uint8_t*)(uintptr_t)wad->addr;
    }
    lump_playpal = FindLump("PLAYPAL");
    lump_colormap = FindLump("COLORMAP");
    lump_title = FindLump("TITLEPIC");
    lump_logo = FindLump("M_DOOM");
    /* Fundo: um piso do proprio jogo ladrilhado, o primeiro desta lista que a
     * WAD tem (todas tem algum) */
    static const char* const flat_names[] = {"FLOOR7_2", "FLAT5_4", "FLOOR4_8",
                                             "FLOOR0_1", "FLAT1",   "CEIL3_5",
                                             "FLOOR5_1"};

    for (unsigned i = 0;
         i < sizeof(flat_names) / sizeof(flat_names[0]) && lump_flat == NULL;
         i++) {
        lump_flat = FindLump(flat_names[i]);
    }
    lump_skull[0] = FindLump("M_SKULL1");
    lump_skull[1] = FindLump("M_SKULL2");
    if (lump_playpal == NULL || lump_colormap == NULL) {
        return 0;
    }
    memcpy(palette_rgb, lump_playpal, sizeof(palette_rgb));
    for (int c = FONT_FIRST; c <= FONT_LAST; c++) {
        snprintf(name, sizeof(name), "STCFN%03d", c);
        glyph[c] = FindLump(name);
    }
    for (int i = 0; i < 256; i++) {
        palette12[i] = (uint16_t)(((lump_playpal[3 * i] >> 4) << 8) |
                                  ((lump_playpal[3 * i + 1] >> 4) << 4) |
                                  (lump_playpal[3 * i + 2] >> 4));
        /* Os itens saem num cinza claro e os textos de apoio num cinza mais
         * escuro, ambos com o brilho da fonte */
        map_gray[i] = NearestGray(Luma(i) * 3 / 2 + 120);
        map_dim[i] = NearestGray(Luma(i) * 3 / 4 + 60);
    }
    DoomLogoSetPalette(palette12);
    return 1;
}

/* Desenha um pixel do buffer, cortado nas bordas */
static void PutPixel(int x, int y, uint8_t value) {
    if (x >= 0 && x < SCREEN_W && y >= 0 && y < SCREEN_H) {
        screen[y * SCREEN_W + x] = value;
    }
}

/*
 * Desenha um patch do DOOM em (x, y), ampliado `scale` vezes, descontando o
 * deslocamento do proprio patch como faz o V_DrawPatch; `map` troca as cores
 * (NULL desenha como esta). O patch e uma lista de colunas, cada uma uma lista
 * de trechos (posicao, comprimento e pixels) terminada por 0xFF.
 */
static void DrawPatch(const uint8_t* patch, int x, int y, int scale,
                      const uint8_t* map) {
    int width = (int)Rd16(patch);
    int left = Rd16s(patch + 4);
    int top = Rd16s(patch + 6);

    x -= left * scale;
    y -= top * scale;
    for (int col = 0; col < width; col++) {
        const uint8_t* post = patch + Rd32(patch + 8 + 4 * col);

        while (post[0] != 0xFFu) {
            int start = post[0];
            int length = post[1];
            const uint8_t* pixels = post + 3;

            for (int i = 0; i < length; i++) {
                uint8_t value = map != NULL ? map[pixels[i]] : pixels[i];

                for (int sy = 0; sy < scale; sy++) {
                    for (int sx = 0; sx < scale; sx++) {
                        PutPixel(x + col * scale + sx,
                                 y + (start + i) * scale + sy, value);
                    }
                }
            }
            post += length + 4;
        }
    }
}

/* Largura em pixels de um texto na fonte pequena, ampliado `scale` vezes */
static int TextWidth(const char* text, int scale) {
    int width = 0;

    for (; *text != '\0'; text++) {
        int c = (*text >= 'a' && *text <= 'z') ? *text - 'a' + 'A' : *text;

        if (c >= FONT_FIRST && c <= FONT_LAST && glyph[c] != NULL) {
            width += (int)Rd16(glyph[c]) * scale;
        } else {
            width += SPACE_WIDTH * scale;
        }
    }
    return width;
}

/* Desenha um texto na fonte pequena em (x, y) */
static void DrawText(const char* text, int x, int y, int scale,
                     const uint8_t* map) {
    for (; *text != '\0'; text++) {
        int c = (*text >= 'a' && *text <= 'z') ? *text - 'a' + 'A' : *text;

        if (c >= FONT_FIRST && c <= FONT_LAST && glyph[c] != NULL) {
            DrawPatch(glyph[c], x, y, scale, map);
            x += (int)Rd16(glyph[c]) * scale;
        } else {
            x += SPACE_WIDTH * scale;
        }
    }
}

/* Texto centrado na tela */
static void DrawTextCentered(const char* text, int y, int scale,
                             const uint8_t* map) {
    DrawText(text, (SCREEN_W - TextWidth(text, scale)) / 2, y, scale, map);
}

/* Escurece o retangulo [x0, x1) x [y0, y1) com um mapa do COLORMAP */
static void ShadeRect(int x0, int y0, int x1, int y1, int map_index) {
    const uint8_t* map = lump_colormap + 256 * map_index;

    for (int y = y0; y < y1; y++) {
        for (int x = x0; x < x1; x++) {
            screen[y * SCREEN_W + x] = map[screen[y * SCREEN_W + x]];
        }
    }
}

/* Fundo: um piso do DOOM (64x64) ladrilhado e escurecido, que deixa o logo e os
 * itens legiveis; preto se a WAD nao traz nenhum */
static void DrawBackground(void) {
    memset(screen, 0, sizeof(screen));
    if (lump_flat != NULL && lump_colormap != NULL) {
        const uint8_t* map = lump_colormap + 256 * MAP_BACKGROUND;

        for (int y = 0; y < SCREEN_H; y++) {
            for (int x = 0; x < SCREEN_W; x++) {
                screen[y * SCREEN_W + x] =
                    map[lump_flat[(y & 63) * 64 + (x & 63)]];
            }
        }
    }
}

/* O logo do Insper em vermelho sangue, no canto superior esquerdo (o FPS do
 * jogo fica no direito) */
static void DrawInsperLogo(void) { DoomLogoDraw(screen, SCREEN_W, 2, 2); }

/* O logo "DOOM" do menu original, na mesma posicao (94, 2) */
static void DrawLogo(void) {
    if (lump_logo != NULL) {
        DrawPatch(lump_logo, 94, 2, 1, NULL);
    }
}

/* A caveira do DOOM, que pisca entre dois quadros, com o canto superior
 * esquerdo em (x, y) */
static void DrawSkull(int x, int y, int blink) {
    if (lump_skull[blink] != NULL) {
        DrawPatch(lump_skull[blink], x, y, 1, NULL);
    }
}

/* Texto de ajuda no rodape */
static void DrawHelp(const char* text) {
    DrawTextCentered(text, SCREEN_H - 11, 1, map_dim);
}

/* Pagina dos jogos, no desenho do menu principal do DOOM: o logo no alto, os
 * itens na mesma coluna e a caveira que pisca ao lado do escolhido. Em vez de
 * New Game, Options e os outros, cada item e um jogo. */
static void DrawGames(int selected, int blink) {
    const int item_x = 72;
    const int item_y = 64;
    const int line = 16;

    DrawBackground();
    DrawLogo();
    DrawInsperLogo();
    for (int i = 0; i < DOOM_ACTIVE_MENU_GAME_COUNT; i++) {
        DrawText(DOOM_ACTIVE_MENU_GAMES[i].title, item_x, item_y + line * i, 2,
                 NULL);
    }
    DrawText("DEMOS", item_x, item_y + line * DOOM_ACTIVE_MENU_GAME_COUNT, 2,
             NULL);
    DrawSkull(item_x - 32, item_y + line * selected - 5, blink);
    DrawTextCentered(selected < DOOM_ACTIVE_MENU_GAME_COUNT
                         ? DOOM_ACTIVE_MENU_GAMES[selected].subtitle
                         : "PLAY ANY DEMO OF THE WADS ON THE CARD",
                     SCREEN_H - 26, 1, map_gray);
    DrawHelp("UP DOWN OR W S MOVE   ENTER CHOOSES");
}

/* Demos de cada jogo: o DOOM traz 4 (DEMO1 a DEMO4) e os demais 3; o Master
 * Levels nao tem demo. Cada item e um par (jogo, demo), montado uma vez a
 * partir da tabela de jogos. */
#define DEMO_MAX 24
#define DEMO_ROWS 7
#define DEMO_COL_X 62
#define DEMO_COL_WIDTH 128

struct DemoItem {
    int game;
    int number;
    char label[24];
};

static struct DemoItem demo_items[DEMO_MAX];
static int demo_count;

/* Quantos demos tem a IWAD: 4 no DOOM, 3 nos outros. */
static int DemosOfWad(const char* wad) {
    return (strncmp(wad, "doom.", 5) == 0 || strncmp(wad, "doom1", 5) == 0) ? 4
                                                                            : 3;
}

/* Monta a lista de demos uma vez. */
static void DemoItemsBuild(void) {
    if (demo_count != 0) {
        return;
    }
    for (int g = 0; g < DOOM_ACTIVE_MENU_GAME_COUNT && demo_count < DEMO_MAX;
         g++) {
        const char* wad;
        int total;

        if (DOOM_ACTIVE_MENU_GAMES[g].iwad < 0) {
            continue;
        }
        wad = DOOM_ACTIVE_WAD_TABLE[DOOM_ACTIVE_MENU_GAMES[g].iwad].name;
        total = DemosOfWad(wad);
        for (int n = 1; n <= total && demo_count < DEMO_MAX; n++) {
            struct DemoItem* it = &demo_items[demo_count++];
            char base[16];
            size_t k = 0;

            for (; wad[k] != '\0' && wad[k] != '.' && k < sizeof(base) - 1;
                 k++) {
                base[k] = (char)((wad[k] >= 'a' && wad[k] <= 'z') ? wad[k] - 32
                                                                  : wad[k]);
            }
            base[k] = '\0';
            it->game = g;
            it->number = n;
            snprintf(it->label, sizeof(it->label), "%s DEMO%d", base, n);
        }
    }
}

/* Pagina dos demos: colunas de DEMO_ROWS itens; a caveira fica a 34 px do item,
 * entre as colunas, sem cobrir o texto da coluna anterior. */
static void DrawDemos(int selected, int blink) {
    DrawBackground();
    DrawLogo();
    DrawInsperLogo();
    ShadeRect(28, 44, SCREEN_W - 28, SCREEN_H - 18, MAP_PANEL);
    DrawTextCentered("DEMOS", 46, 2, NULL);
    for (int i = 0; i < demo_count; i++) {
        int x = DEMO_COL_X + (i / DEMO_ROWS) * DEMO_COL_WIDTH;
        int y = 70 + (i % DEMO_ROWS) * 14;

        DrawText(demo_items[i].label, x, y, 1,
                 (i == selected) ? NULL : map_gray);
        if (i == selected) {
            DrawSkull(x - 34, y - 12, blink);
        }
    }
    DrawHelp("MOVE   ENTER RUNS   ESC BACK");
}

/* Pagina do Master Levels: duas colunas de dez fases */
static void DrawMasters(int selected, int blink) {
    char label[16];

    DrawBackground();
    DrawLogo();
    DrawInsperLogo();
    ShadeRect(28, 44, SCREEN_W - 28, SCREEN_H - 18, MAP_PANEL);
    DrawTextCentered("MASTER LEVELS", 46, 2, NULL);
    for (int i = 0; i < DOOM_ACTIVE_MENU_MASTER_COUNT; i++) {
        int col = i / MASTER_ROWS;
        int row = i % MASTER_ROWS;
        int x = 46 + col * 146;
        int y = 70 + row * 11;
        const uint8_t* map = (i == selected) ? NULL : map_gray;

        DrawText(DOOM_ACTIVE_MENU_MASTERS[i].title, x, y, 1, map);
        snprintf(label, sizeof(label), "MAP%02d",
                 DOOM_ACTIVE_MENU_MASTERS[i].map);
        DrawText(label, x + 72, y, 1, (i == selected) ? NULL : map_dim);
        if (i == selected) {
            DrawSkull(x - 34, y - 12, blink);
        }
    }
    DrawHelp("MOVE   ENTER CHOOSES   ESC BACK");
}

/* Mostra o buffer no VIDEO */
static void Present(void) { DoomVideoPresent(screen, palette_rgb); }

#ifdef DOOM_MENU_SCRIPT
/* Teclas do teste no Spike (DOOM_MENU_SCRIPT): u e d movem, l e r mudam de
 * coluna, e escolhe, b volta, p guarda a tela */
static int ScriptedKey(int* snapshot) {
    static const char* script = DOOM_MENU_SCRIPT;

    *snapshot = 0;
    if (*script == 'p') {
        *snapshot = 1;
        script++;
        return 0;
    }
    switch (*script == '\0' ? '\0' : *script++) {
        case 'u':
            return KEY_UPARROW;
        case 'd':
            return KEY_DOWNARROW;
        case 'l':
            return KEY_LEFTARROW;
        case 'r':
            return KEY_RIGHTARROW;
        case 'e':
            return KEY_ENTER;
        case 'b':
            return KEY_ESCAPE;
        default:
            return -1;
    }
}
#endif

#ifndef DOOM_MENU_SCRIPT
/* Tecla vinda do computador pela caixa de teclas (JTAG): a tecla unica da
 * palavra 0 ou a proxima da fila; 0 se nao ha. */
static int BoxKey(void) {
    static uint32_t last_batch;
    static uint32_t queue_next;
    static uint32_t queue_len;
    volatile uint32_t* box =
        (volatile uint32_t*)(uintptr_t)DOOM_MENU_KEYBOX_ADDR;
    uint32_t code = box[0];

    /* Um numero de lote novo reinicia a leitura da fila */
    if (box[41] != last_batch) {
        last_batch = box[41];
        queue_next = 0u;
        queue_len = box[40] > 32u ? 32u : box[40];
    }
    if (code == 0u && queue_next < queue_len) {
        code = box[8u + queue_next++];
    } else if (code != 0u) {
        box[0] = 0u;
    }
    if (code == 0u) {
        return 0;
    }
    box[1] = box[1] + 1u;
    switch ((char)code) {
        case 'u':
            return KEY_UPARROW;
        case 'd':
            return KEY_DOWNARROW;
        case 'l':
            return KEY_LEFTARROW;
        case 'r':
            return KEY_RIGHTARROW;
        case 'e':
            return KEY_ENTER;
        case 'b':
            return KEY_ESCAPE;
        default:
            return 0;
    }
}
#endif

/* Proxima tecla pressionada do teclado (ou do roteiro de teste); 0 se nao ha */
static int NextKey(int* snapshot) {
    *snapshot = 0;
#ifdef DOOM_MENU_SCRIPT
    return ScriptedKey(snapshot);
#else
    int pressed;
    unsigned char key;
    int box_key = BoxKey();

    if (box_key != 0) {
        return box_key;
    }
    DoomKbdPoll();
    while (DoomKbdPop(&pressed, &key)) {
        if (pressed) {
            return key;
        }
    }
    return 0;
#endif
}

/* Traduz a tecla para as acoes do menu */
enum MenuAction {
    kActNone,
    kActUp,
    kActDown,
    kActLeft,
    kActRight,
    kActSelect,
    kActBack,
    kActEnd
};

/* Traduz uma tecla do jogo na ação do menu. */
static enum MenuAction ActionOf(int key) {
    switch (key) {
        case KEY_UPARROW:
        case 'w':
            return kActUp;
        case KEY_DOWNARROW:
        case 's':
            return kActDown;
        case KEY_LEFTARROW:
        case 'a':
            return kActLeft;
        case KEY_RIGHTARROW:
        case 'd':
            return kActRight;
        case KEY_ENTER:
        case 'e':
        case ' ':
            return kActSelect;
        case KEY_ESCAPE:
        case KEY_BACKSPACE:
            return kActBack;
        case -1:
            return kActEnd;
        default:
            return kActNone;
    }
}

/*
 * Tela de carga: depois da escolha, o jogo leva alguns segundos lendo as
 * texturas e os sprites da fase (do cartao SD, no modo sob demanda) antes do
 * primeiro quadro, e a tela ficaria parada no menu. Esta tela mostra o nome do
 * que esta abrindo, um bloco que anda e quantos MB ja vieram do cartao, e some
 * quando o jogo desenha o primeiro quadro.
 */
static int loading_active;
/* Nome do jogo mostrado na tela de carga. */
static char loading_name[48];
/* Blocos lidos quando a carga começou. */
static uint32_t loading_base;
/* Blocos lidos na última atualização da tela de carga. */
static uint32_t loading_last;

/* Repinta o retangulo [x0, x1) x [y0, y1) com o fundo (o piso ladrilhado) */
static void LoadingBgRect(int x0, int y0, int x1, int y1) {
    const uint8_t* map = lump_colormap + 256 * MAP_BACKGROUND;

    for (int y = y0; y < y1; y++) {
        for (int x = x0; x < x1; x++) {
            screen[y * SCREEN_W + x] =
                (lump_flat != NULL) ? map[lump_flat[(y & 63) * 64 + (x & 63)]]
                                    : 0u;
        }
    }
}

/* A parte que muda: a barra com o bloco que anda e o contador de MB lidos */
static void DrawLoadingDynamic(uint32_t blocks) {
    char text[40];
    uint32_t tenths = (blocks * 10u) / 2048u;
    uint8_t frame_color = NearestGray(70);
    uint8_t fill_color = NearestGray(235);
    int block_x = 62 + (int)((blocks / 24u) % 150u);

    LoadingBgRect(40, 126, 280, 172);
    for (int x = 60; x < 260; x++) {
        screen[138 * SCREEN_W + x] = frame_color;
        screen[149 * SCREEN_W + x] = frame_color;
    }
    for (int y = 138; y < 150; y++) {
        screen[y * SCREEN_W + 60] = frame_color;
        screen[y * SCREEN_W + 259] = frame_color;
    }
    for (int y = 140; y < 148; y++) {
        for (int x = block_x; x < block_x + 46; x++) {
            screen[y * SCREEN_W + x] = fill_color;
        }
    }
    snprintf(text, sizeof(text), "READING SD CARD  %u.%u MB",
             (unsigned)(tenths / 10u), (unsigned)(tenths % 10u));
    DrawTextCentered(text, 156, 1, map_gray);
    Present();
}

#if defined(DOOM_SD_LOAD) || defined(DOOM_SD_DEMAND)
/* Atualiza a barra de progresso da carga a cada bloco lido. */
static void LoadingTick(uint32_t blocks) {
    if (loading_active != 0 && blocks - loading_last >= 48u) {
        loading_last = blocks;
        DrawLoadingDynamic(blocks - loading_base);
    }
}
#endif

/* Desenha a tela de carga de `name` (a parte fixa) e liga o acompanhamento da
 * leitura do cartao */
static void LoadingBegin(const char* name) {
    int scale = (TextWidth(name, 2) <= SCREEN_W - 24) ? 2 : 1;

    snprintf(loading_name, sizeof(loading_name), "%s", name);
    DrawBackground();
    DrawLogo();
    DrawInsperLogo();
    DrawTextCentered("LOADING", 76, 2, NULL);
    DrawTextCentered(loading_name, 100, scale, map_gray);
    loading_active = 1;
#if defined(DOOM_SD_LOAD) || defined(DOOM_SD_DEMAND)
    loading_base = DoomSdBlocksRead();
    loading_last = loading_base;
    doom_sd_progress_cb = LoadingTick;
#else
    loading_base = 0u;
    loading_last = 0u;
#endif
    DrawLoadingDynamic(0u);
#ifdef DOOM_MENU_DUMP
    DoomVideoSnapshot(screen, palette12);
#endif
}

#ifdef DOOM_SD_DEMAND
/* Palavras do bloco de resultado com o instantaneo do cartao no primeiro
 * quadro. */
enum {
    kLoadBlocks = 17,
    kLoadReadCalls = 18,
    kLoadWaitUs = 19,
    kLoadMaxReadUs = 20,
    kLoadMs = 21
};
#endif

/* Encerra a tela de carga. */
void DoomMenuLoadingEnd(void) {
    loading_active = 0;
#if defined(DOOM_SD_LOAD) || defined(DOOM_SD_DEMAND)
    doom_sd_progress_cb = NULL;
#endif
#ifdef DOOM_SD_DEMAND
    {
        /* O cartao ate o primeiro quadro (a carga da fase), nas palavras 17 a
         * 21 do bloco de resultado: o que vem depois e o cartao durante o
         * jogo (a diferenca para o fim da execucao). */
        volatile uint32_t* result =
            (volatile uint32_t*)(uintptr_t)DOOM_RESULT_ADDR;
        const struct DoomSdStats* st = DoomSdStats();

        result[kLoadBlocks] = st->blocks;
        result[kLoadReadCalls] = st->read_calls;
        result[kLoadWaitUs] = st->wait_us;
        result[kLoadMaxReadUs] = st->max_read_us;
        result[kLoadMs] = DG_GetTicksMs();
    }
#endif
}

/* A SDRAM guarda o que a imagem anterior deixou: zera a caixa de teclas antes
 * do primeiro uso. */
static void BoxReset(void) {
    volatile uint32_t* box =
        (volatile uint32_t*)(uintptr_t)DOOM_MENU_KEYBOX_ADDR;

    box[0] = 0u;
    box[1] = 0u;
    box[3] = 0u;
    box[40] = 0u;
    box[41] = 0u;
}

/* Mostra o menu, espera a escolha e a devolve em choice. */
void DoomMenuRun(struct DoomMenuChoice* choice) {
    int page = 0;
    int game = 0;
    int master = 0;
    int demo = 0;
    int last_blink = -1;
    int redraw = 1;
    int have_assets =
        AssetsInit(&DOOM_ACTIVE_WAD_TABLE[DOOM_ACTIVE_MENU_GAMES[0].iwad]);

    /* Sem lumps de arte o menu nao tem como desenhar: escolhe o primeiro jogo
     */
    if (!have_assets) {
        printf(
            "[DOOM] menu: a WAD %s nao tem PLAYPAL e COLORMAP, abrindo o "
            "primeiro jogo\n",
            DOOM_ACTIVE_WAD_TABLE[DOOM_ACTIVE_MENU_GAMES[0].iwad].name);
        choice->iwad = DOOM_ACTIVE_MENU_GAMES[0].iwad;
        choice->pwad = -1;
        choice->map = 0;
        choice->demo = NULL;
        return;
    }
    DemoItemsBuild();
    BoxReset();

    for (;;) {
        int blink = (int)((DG_GetTicksMs() / SKULL_BLINK_MS) & 1u);
        int snapshot;
        int key;
        enum MenuAction action;

        if (redraw || blink != last_blink) {
            ((volatile uint32_t*)(uintptr_t)DOOM_MENU_KEYBOX_ADDR)[2] =
                ((uint32_t)page << 8) |
                (uint32_t)(page == 0 ? game : (page == 1 ? master : demo));
            if (page == 0) {
                DrawGames(game, blink);
            } else if (page == 1) {
                DrawMasters(master, blink);
            } else {
                DrawDemos(demo, blink);
            }
            Present();
            last_blink = blink;
            redraw = 0;
        }
        key = NextKey(&snapshot);
        action = ActionOf(key);
        if (snapshot) {
            DoomVideoSnapshot(screen, palette12);
        }
        if (action == kActNone) {
            continue;
        }
        redraw = 1;
        if (page == 0) {
            if (action == kActUp && game > 0) {
                game--;
            } else if (action == kActDown &&
                       game < DOOM_ACTIVE_MENU_GAME_COUNT) {
                game++;
            } else if (action == kActSelect || action == kActEnd) {
                if (game == DOOM_ACTIVE_MENU_GAME_COUNT) {
                    page = 2;
                } else if (game == DOOM_ACTIVE_MENU_MASTER_INDEX) {
                    page = 1;
                } else {
                    choice->iwad = DOOM_ACTIVE_MENU_GAMES[game].iwad;
                    choice->pwad = -1;
                    choice->map = 0;
                    choice->demo = NULL;
                    LoadingBegin(DOOM_ACTIVE_MENU_GAMES[game].title);
                    return;
                }
            }
        } else if (page == 2) {
            if (action == kActUp && demo % DEMO_ROWS > 0) {
                demo--;
            } else if (action == kActDown && demo % DEMO_ROWS < DEMO_ROWS - 1 &&
                       demo < demo_count - 1) {
                demo++;
            } else if (action == kActLeft && demo >= DEMO_ROWS) {
                demo -= DEMO_ROWS;
            } else if (action == kActRight && demo + DEMO_ROWS < demo_count) {
                demo += DEMO_ROWS;
            } else if (action == kActBack) {
                page = 0;
            } else if (action == kActSelect || action == kActEnd) {
                static char demo_name[8];

                choice->iwad =
                    DOOM_ACTIVE_MENU_GAMES[demo_items[demo].game].iwad;
                choice->pwad = -1;
                choice->map = 0;
                snprintf(demo_name, sizeof(demo_name), "demo%d",
                         demo_items[demo].number);
                choice->demo = demo_name;
                LoadingBegin(demo_items[demo].label);
                return;
            }
        } else {
            if (action == kActUp && master % MASTER_ROWS > 0) {
                master--;
            } else if (action == kActDown &&
                       master % MASTER_ROWS < MASTER_ROWS - 1 &&
                       master < DOOM_ACTIVE_MENU_MASTER_COUNT - 1) {
                master++;
            } else if (action == kActLeft && master >= MASTER_ROWS) {
                master -= MASTER_ROWS;
            } else if (action == kActRight &&
                       master + MASTER_ROWS < DOOM_ACTIVE_MENU_MASTER_COUNT) {
                master += MASTER_ROWS;
            } else if (action == kActBack) {
                page = 0;
            } else if (action == kActSelect || action == kActEnd) {
                choice->iwad = DOOM_ACTIVE_MENU_MASTER_IWAD;
                choice->pwad = DOOM_ACTIVE_MENU_MASTERS[master].wad;
                choice->map = DOOM_ACTIVE_MENU_MASTERS[master].map;
                choice->demo = NULL;
                {
                    char name[48];

                    snprintf(name, sizeof(name), "MASTER: %s",
                             DOOM_ACTIVE_MENU_MASTERS[master].title);
                    LoadingBegin(name);
                }
                return;
            }
        }
    }
}
