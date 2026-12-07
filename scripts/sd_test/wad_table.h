/* Tabela de teste do driver do cartao no cocotb: uma WAD com endereco da SDRAM
 * (o caminho da JTAG). */
#ifndef DOOM_WAD_TABLE_H
#define DOOM_WAD_TABLE_H
#include "doom_menu.h"
/* Número de WADs da tabela de teste. */
#define DOOM_WAD_COUNT 1
/* Tabela de WADs de teste. */
static const struct DoomWadEntry kDoomWadTable[DOOM_WAD_COUNT] = {
    {"doom.wad", 0x40100000U, 12408292U},
};
/* Jogos de teste do menu. */
static const struct DoomMenuGame kDoomMenuGames[] = {
    {"ULTIMATE DOOM", "4 EPISODES - 36 LEVELS", 0},
};
/* Número de jogos do menu de teste. */
#define DOOM_MENU_GAME_COUNT 1
/* Índice do item MASTER LEVELS, ausente no teste. */
#define DOOM_MENU_MASTER_INDEX -1
/* Índice da WAD base do Master Levels, ausente no teste. */
#define DOOM_MENU_MASTER_IWAD -1
/* Fases de teste do Master Levels. */
static const struct DoomMenuMaster kDoomMenuMasters[] = {
    {"", -1, 0},
};
/* Número de fases do Master Levels de teste. */
#define DOOM_MENU_MASTER_COUNT 0
#endif
