/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Tabelas de WADs ativas do jogo. O wad_table.h gerado traz as tabelas fixas
 * (kDoomWadTable, kDoomMenuGames, kDoomMenuMasters) e seus contadores; este
 * cabeçalho dá os nomes que o menu, o main e o backend de WAD usam. No modo
 * DOOM_SD_DEMAND eles passam a ser as tabelas e os contadores que doom_sd.c
 * preenche em tempo de execução (do índice do cartão ou, sem cartão, da cópia
 * da tabela fixa); sem DOOM_SD_DEMAND são as tabelas fixas. As macros só
 * expandem no ponto de uso, então a ordem dos #include em relação ao
 * wad_table.h não importa.
 */

#ifndef DOOM_WAD_SRC_H
#define DOOM_WAD_SRC_H

#ifdef DOOM_SD_DEMAND

#include "doom_menu.h"
#include "doom_sd.h"

/* Contadores das tabelas dinâmicas */
struct DoomDynTables {
    int wad_count;
    int game_count;
    int master_count;
    int master_index; /* índice do item "MASTER LEVELS" no menu, ou -1 */
    int master_iwad;  /* índice da WAD base (doom2.wad) das fases, ou -1 */
};

/* Contadores das tabelas dinâmicas. */
extern struct DoomDynTables doom_dyn;
/* Tabela dinâmica de WADs. */
extern struct DoomWadEntry doom_dyn_wad_table[DOOM_SD_MAX_WADS];
/* Jogos dinâmicos do menu. */
extern struct DoomMenuGame doom_dyn_games[DOOM_SD_MAX_WADS + 1];
/* Fases dinâmicas do Master Levels. */
extern struct DoomMenuMaster doom_dyn_masters[DOOM_SD_MAX_WADS];

/* Contadores e tabelas ativos: os dinâmicos, preenchidos pelo cartão */
#define DOOM_ACTIVE_WAD_COUNT (doom_dyn.wad_count)
/* Quantidade ativa de jogos do menu. */
#define DOOM_ACTIVE_MENU_GAME_COUNT (doom_dyn.game_count)
/* Índice ativo do item MASTER LEVELS. */
#define DOOM_ACTIVE_MENU_MASTER_INDEX (doom_dyn.master_index)
/* Índice ativo da WAD base do Master Levels. */
#define DOOM_ACTIVE_MENU_MASTER_IWAD (doom_dyn.master_iwad)
/* Quantidade ativa de fases do Master Levels. */
#define DOOM_ACTIVE_MENU_MASTER_COUNT (doom_dyn.master_count)
/* Tabela ativa de WADs. */
#define DOOM_ACTIVE_WAD_TABLE doom_dyn_wad_table
/* Jogos ativos do menu. */
#define DOOM_ACTIVE_MENU_GAMES doom_dyn_games
/* Fases ativas do Master Levels. */
#define DOOM_ACTIVE_MENU_MASTERS doom_dyn_masters

#else

/* Contadores e tabelas ativos: os fixos de wad_table.h */
#define DOOM_ACTIVE_WAD_COUNT DOOM_WAD_COUNT
/* Quantidade ativa de jogos do menu. */
#define DOOM_ACTIVE_MENU_GAME_COUNT DOOM_MENU_GAME_COUNT
/* Índice ativo do item MASTER LEVELS. */
#define DOOM_ACTIVE_MENU_MASTER_INDEX DOOM_MENU_MASTER_INDEX
/* Índice ativo da WAD base do Master Levels. */
#define DOOM_ACTIVE_MENU_MASTER_IWAD DOOM_MENU_MASTER_IWAD
/* Quantidade ativa de fases do Master Levels. */
#define DOOM_ACTIVE_MENU_MASTER_COUNT DOOM_MENU_MASTER_COUNT
/* Tabela ativa de WADs. */
#define DOOM_ACTIVE_WAD_TABLE kDoomWadTable
/* Jogos ativos do menu. */
#define DOOM_ACTIVE_MENU_GAMES kDoomMenuGames
/* Fases ativas do Master Levels. */
#define DOOM_ACTIVE_MENU_MASTERS kDoomMenuMasters

#endif /* DOOM_SD_DEMAND */

#endif
