/* Troca do doom_sd.c por leitura direta de uma imagem de arquivo: roda o FatFs
 * e o doom_fatfs.c no host, sem simulador (verificacao rapida das imagens e do
 * leitor; o cocotb prova o mesmo caminho pelo VHDL). */
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "doom_menu.h"
#include "doom_sd.h"
#include "doom_wad_src.h"

/* Contadores das tabelas dinâmicas. */
struct DoomDynTables doom_dyn;
/* Tabela dinâmica de WADs. */
struct DoomWadEntry doom_dyn_wad_table[DOOM_SD_MAX_WADS];
/* Jogos dinâmicos do menu. */
struct DoomMenuGame doom_dyn_games[DOOM_SD_MAX_WADS + 1];
/* Fases dinâmicas do Master Levels. */
struct DoomMenuMaster doom_dyn_masters[DOOM_SD_MAX_WADS];
/* Descritor do arquivo de imagem e estado de WADs no cartão. */
static int fd = -1, on_card;
/* Blocos lidos da imagem. */
uint32_t blocks;
/* Abre a imagem do cartão. O rótulo __asm__ (extensão do GCC, sem equivalente
 * na norma) mantém o símbolo host_open, que o hostcheck.py chama por ctypes. */
int HostOpen(const char* path) __asm__("host_open");
/* Abre o arquivo de imagem do cartão. */
int HostOpen(const char* path) {
    fd = open(path, O_RDONLY);
    return fd;
}
/* Diz se a imagem foi aberta. */
int DoomSdIsReady(void) { return fd >= 0; }
/* Inicialização do cartão: nada a fazer no computador. */
int DoomSdInit(void) { return 0; }
/* Capacidade fictícia do cartão, em setores. */
uint32_t DoomSdSectorCount(void) { return 1; }
/* Lê um setor da imagem. */
int DoomSdReadBlock(uint32_t sector, void* dst) {
    blocks++;
    return pread(fd, dst, 512, (off_t)sector * 512) == 512 ? 0 : -3;
}
/* Relógio fictício, sempre zero. */
uint32_t DoomSdNowUs(void) { return 0; }
/* Contagem de tempo ignorada no computador. */
void DoomSdAccount(uint32_t e) { (void)e; }
/* Registra se as WADs estão no cartão. */
void DoomSdSetOnCard(int v) { on_card = v; }
/* Diz se as WADs estão no cartão. */
int DoomSdWadsOnCard(void) { return on_card; }
