/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Backend de WAD em memoria para a doomgeneric.
 *
 * Substitui o w_file_stdc.c da doomgeneric: define a classe `stdc_wad_file`
 * (o nome que o w_file.c procura) lendo a WAD com memcpy de uma imagem que ja
 * esta na RAM. Nao usa open, read nem lseek, que a picolibc nao fornece.
 *
 * A origem da imagem tem duas formas:
 *  - build do Spike: a WAD e embutida no ELF (objcopy -I binary) e os
 *    simbolos _binary_doom1_wad_start e _binary_doom1_wad_end a delimitam;
 *  - placa: DOOM_WAD_ADDR e DOOM_WAD_SIZE (-D) apontam para a regiao da SDRAM
 *    onde a JTAG deixou a WAD;
 *  - cartao SD (DOOM_SD_DEMAND, doom_sd.h): a entrada da tabela guarda o setor
 * inicial da WAD no cartao e cada leitura vira leitura de blocos do cartao, sem
 * copia previa para a SDRAM; sem cartao vale a tabela fixa, como acima;
 *  - menu (DOOM_MENU): varias WADs na SDRAM, cada uma no endereco da tabela
 * wad_table.h que scripts/wads.py gera; o jogo as abre pelo nome (doom2.wad,
 * plutonia.wad, attack.wad, ...), sem diferenciar maiusculas de minusculas e
 * sem olhar a pasta.
 */

#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "doomtype.h"
#include "w_file.h"
#include "z_zone.h"

/* Substituto de M_FileExists pelo ld --wrap, que o linker resolve pelo símbolo
 * __wrap_M_FileExists (rótulo __asm__, extensão do GCC sem equivalente na
 * norma). */
boolean WrapMFileExists(char* filename) __asm__("__wrap_M_FileExists");

#ifdef DOOM_MENU

#include "doom_wad_src.h"
#include "wad_table.h"

/* Uma WAD aberta: o w_file.c ve so o inicio (wad_file_t); a entrada da tabela
 * vem logo depois */
typedef struct {
    wad_file_t base;
    const struct DoomWadEntry* entry;
} MemWad;

/* Minuscula de um caractere ASCII */
static char Lower(char c) {
    return (c >= 'A' && c <= 'Z') ? (char)(c - 'A' + 'a') : c;
}

/* Acha a WAD da tabela pelo nome do arquivo, ignorando a pasta e as maiusculas;
 * NULL se nao ha */
static const struct DoomWadEntry* WadLookup(const char* path) {
    const char* name = path;

    for (const char* p = path; *p != '\0'; p++) {
        if (*p == '/' || *p == '\\') {
            name = p + 1;
        }
    }
    for (int i = 0; i < DOOM_ACTIVE_WAD_COUNT; i++) {
        const char* want = DOOM_ACTIVE_WAD_TABLE[i].name;
        const char* got = name;

        while (*want != '\0' && Lower(*got) == *want) {
            want++;
            got++;
        }
        if (*want == '\0' && *got == '\0') {
            return &DOOM_ACTIVE_WAD_TABLE[i];
        }
    }
    return NULL;
}

/* Informa ao w_wad.c se o caminho e uma WAD da tabela (substitui o fopen do
 * M_FileExists) */
boolean WrapMFileExists(char* filename) { return WadLookup(filename) != NULL; }

/* Classe de arquivo de WAD da doomgeneric, definida mais abaixo. */
extern wad_file_class_t stdc_wad_file;

/* Abre uma WAD da tabela: a estrutura vive no heap da zona, sem arquivo
 * associado */
static wad_file_t* MemWadOpen(char* path) {
    const struct DoomWadEntry* entry = WadLookup(path);
    MemWad* result;

    if (entry == NULL) {
        return NULL;
    }
    result = Z_Malloc(sizeof(MemWad), PU_STATIC, 0);
    result->base.file_class = &stdc_wad_file;
#ifdef DOOM_SD_DEMAND
    /* WAD no cartao: sem mapa, cada leitura vai ao cartao */
    result->base.mapped =
        DoomSdWadsOnCard() ? NULL : (byte*)(uintptr_t)entry->addr;
#else
    /* WAD ja na SDRAM: o w_wad.c devolve mapped + position, sem copiar o lump
     * para a zona */
    result->base.mapped = (byte*)(uintptr_t)entry->addr;
#endif
    result->base.length = entry->size;
    result->entry = entry;
    return &result->base;
}

/* Fecha a WAD: nada a liberar alem da estrutura */
static void MemWadClose(wad_file_t* wad) { Z_Free(wad); }

/* Copia buffer_len bytes a partir de offset, truncando no fim da WAD aberta */
static size_t MemWadRead(wad_file_t* wad, unsigned int offset, void* buffer,
                         size_t buffer_len) {
    const struct DoomWadEntry* entry = ((MemWad*)wad)->entry;

    if (offset >= entry->size) {
        return 0;
    }
    if (buffer_len > entry->size - offset) {
        buffer_len = entry->size - offset;
    }
#ifdef DOOM_SD_DEMAND
    if (DoomSdWadsOnCard()) {
        /* entry->addr e o setor inicial da WAD no cartao cru (cache de 8
           setores no driver) ou, com FatFs, o indice da WAD na tabela:
           DoomWadRead escolhe o caminho */
        return DoomWadRead(entry->addr, offset, buffer, buffer_len);
    }
#endif
    memcpy(buffer, (const uint8_t*)(uintptr_t)entry->addr + offset, buffer_len);
    return buffer_len;
}

#else

/* Nome que o jogo usa para a WAD (-iwad); qualquer outro caminho nao existe */
#define DOOM_WAD_NAME "doom1.wad"

#ifdef DOOM_WAD_ADDR
/* Imagem da WAD num endereco fixo da SDRAM, definido por -D no build da placa
 */
static const uint8_t* WadImage(void) {
    return (const uint8_t*)(uintptr_t)DOOM_WAD_ADDR;
}
/* Tamanho da WAD na SDRAM, vindo do build. */
static size_t WadImageSize(void) { return (size_t)(DOOM_WAD_SIZE); }
#else
/* Delimitadores da WAD embutida pelo objcopy, cujos símbolos
 * _binary_doom1_wad_* o objcopy fixa. O rótulo __asm__ (extensão do GCC, sem
 * equivalente na norma) mantém o símbolo com esse nome. */
extern const uint8_t kBinaryDoom1WadStart[] __asm__("_binary_doom1_wad_start");
/* Fim da WAD embutida no ELF. */
extern const uint8_t kBinaryDoom1WadEnd[] __asm__("_binary_doom1_wad_end");

/* Imagem da WAD embutida no ELF */
static const uint8_t* WadImage(void) { return kBinaryDoom1WadStart; }

/* Tamanho da WAD embutida no ELF */
static size_t WadImageSize(void) {
    return (size_t)(kBinaryDoom1WadEnd - kBinaryDoom1WadStart);
}
#endif

/* Informa ao w_wad.c se o caminho e a WAD em memoria (substitui o fopen do
 * M_FileExists) */
boolean WrapMFileExists(char* filename) {
    return strcmp(filename, DOOM_WAD_NAME) == 0;
}

/* Classe de arquivo de WAD da doomgeneric, definida mais abaixo. */
extern wad_file_class_t stdc_wad_file;

/* Unica WAD aberta: a estrutura vive no heap da zona, sem arquivo associado */
static wad_file_t* MemWadOpen(char* path) {
    wad_file_t* result;

    if (strcmp(path, DOOM_WAD_NAME) != 0) {
        return NULL;
    }

    result = Z_Malloc(sizeof(wad_file_t), PU_STATIC, 0);
    result->file_class = &stdc_wad_file;
    /* WAD ja na RAM: o w_wad.c devolve mapped + position, sem copiar o lump
     * para a zona */
    result->mapped = (byte*)WadImage();
    result->length = (unsigned int)WadImageSize();
    return result;
}

/* Fecha a WAD: nada a liberar alem da estrutura */
static void MemWadClose(wad_file_t* wad) { Z_Free(wad); }

/* Copia buffer_len bytes a partir de offset, truncando no fim da imagem */
static size_t MemWadRead(wad_file_t* wad, unsigned int offset, void* buffer,
                         size_t buffer_len) {
    size_t size = WadImageSize();

    (void)wad;
    if (offset >= size) {
        return 0;
    }
    if (buffer_len > size - offset) {
        buffer_len = size - offset;
    }
    memcpy(buffer, WadImage() + offset, buffer_len);
    return buffer_len;
}

#endif /* DOOM_MENU */

/* Classe de arquivo de WAD que o w_file.c da doomgeneric procura. */
wad_file_class_t stdc_wad_file = {
    MemWadOpen,
    MemWadClose,
    MemWadRead,
};
