/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Camada de disco do FatFs (diskio.h) sobre o driver do cartao SD nativo
 * (port/doom_sd.c). Somente leitura: o FatFs e compilado com FF_FS_READONLY=1,
 * entao disk_write nao e chamada nem declarada pelo uso. Uma unidade (0).
 *
 * O FatFs entrega destinos de qualquer alinhamento (uma leitura de varios
 * setores vai direto para o buffer do chamador, que pode comecar em endereco
 * impar); o driver grava palavras de 32 bits e pede destino alinhado a 4 bytes,
 * entao o destino desalinhado passa por um buffer de um setor.
 */

#include "doom_diskio.h"

#include <stdint.h>
#include <string.h>

#include "doom_sd.h"

/* Setor intermediario para destinos desalinhados */
static uint32_t bounce[DOOM_SD_SECTOR_BYTES / 4u];

/* Estado da unidade: pronta se o cartão foi inicializado. */
DSTATUS disk_status(BYTE pdrv) {
    if (pdrv != 0u) {
        return STA_NOINIT;
    }
    return DoomSdIsReady() ? 0 : STA_NOINIT;
}

/* Inicializa a unidade, repetindo o init do cartão se preciso. */
DSTATUS disk_initialize(BYTE pdrv) {
    if (pdrv != 0u) {
        return STA_NOINIT;
    }
    /* O SdBoot ja inicializou o cartao: so repete o CMD0 e o resto se ainda
     * nao estiver pronto */
    if (!DoomSdIsReady() && DoomSdInit() != kDoomSdOk) {
        return STA_NOINIT;
    }
    return 0;
}

/* Lê count setores a partir de sector, passando por um buffer se o destino for
 * desalinhado. */
DRESULT disk_read(BYTE pdrv, BYTE* buff, LBA_t sector, UINT count) {
    if (pdrv != 0u || count == 0u) {
        return RES_PARERR;
    }
    if (!DoomSdIsReady()) {
        return RES_NOTRDY;
    }
    for (UINT i = 0; i < count; i++) {
        BYTE* dst = buff + (size_t)i * DOOM_SD_SECTOR_BYTES;
        int status;

        if (((uintptr_t)dst & 3u) == 0u) {
            status = DoomSdReadBlock((uint32_t)sector + i, dst);
        } else {
            status = DoomSdReadBlock((uint32_t)sector + i, bounce);
            if (status == kDoomSdOk) {
                memcpy(dst, bounce, DOOM_SD_SECTOR_BYTES);
            }
        }
        if (status != kDoomSdOk) {
            return RES_ERROR;
        }
    }
    return RES_OK;
}

/* Responde aos pedidos de controle do FatFs: sincronia, tamanho e setor. */
DRESULT disk_ioctl(BYTE pdrv, BYTE cmd, void* buff) {
    if (pdrv != 0u) {
        return RES_PARERR;
    }
    switch (cmd) {
        case CTRL_SYNC:
            return RES_OK; /* somente leitura: nada pendente */
        case GET_SECTOR_COUNT:
            if (DoomSdSectorCount() == 0u) {
                return RES_ERROR;
            }
            *(LBA_t*)buff = DoomSdSectorCount();
            return RES_OK;
        case GET_SECTOR_SIZE:
            *(WORD*)buff = DOOM_SD_SECTOR_BYTES;
            return RES_OK;
        case GET_BLOCK_SIZE:
            *(DWORD*)buff = 1u; /* tamanho de bloco de apagamento desconhecido
                                   (so o f_mkfs usa) */
            return RES_OK;
        default:
            return RES_PARERR;
    }
}
