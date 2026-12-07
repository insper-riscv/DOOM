/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Cartao microSD da DE0-CV pelo periferico SD nativo
 * (Peripherals/src/SD/native), em C, por polling. Inicializa o cartao (SDHC ou
 * SDXC, blocos de 512 bytes, 4 linhas, SD_CLK de 25 MHz), le setores e
 * implementa os dois usos descritos em doom_sd.h: copia do payload para a SDRAM
 * (DOOM_SD_LOAD) e leitura sob demanda das WADs (DOOM_SD_DEMAND). Sem sistema
 * de arquivos.
 *
 * O controlador faz um bloco por comando (buffer de 128 palavras), entao a
 * leitura e um laco de CMD17 e a copia do buffer para a memoria e feita pela
 * CPU, palavra a palavra. DOOM_SD_HOST_TEST troca os registradores, o relogio e
 * a espera por ganchos, para rodar este mesmo arquivo contra o VHDL no cocotb
 * (scripts/sd_test).
 */

#include "doom_sd.h"

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "doom_menu.h"

#ifdef DOOM_SD_DEMAND
/* A tabela fixa do build (WADs na SDRAM) fica guardada em constantes, porque
 * os nomes ativos de doom_wad_src.h passam a ser as tabelas dinâmicas */
#include "wad_table.h"
enum {
    kDoomWadCountStatic = DOOM_WAD_COUNT,
    kDoomMenuGameCountStatic = DOOM_MENU_GAME_COUNT,
    kDoomMenuMasterIndexStatic = DOOM_MENU_MASTER_INDEX,
    kDoomMenuMasterIwadStatic = DOOM_MENU_MASTER_IWAD,
    kDoomMenuMasterCountStatic = DOOM_MENU_MASTER_COUNT
};
/* Tabela fixa de WADs do build, guardada antes da troca pelas dinâmicas. */
static const struct DoomWadEntry* const kDoomWadTableStatic = kDoomWadTable;
/* Jogos do menu da tabela fixa do build. */
static const struct DoomMenuGame* const kDoomMenuGamesStatic = kDoomMenuGames;
/* Fases do Master Levels da tabela fixa do build. */
static const struct DoomMenuMaster* const kDoomMenuMastersStatic =
    kDoomMenuMasters;
#include "doom_wad_src.h"
#endif

/* Registradores do periferico, em palavras
 * (Peripherals/docs/pt-br/SD/sd_native.md, secao 4) */
enum {
    kRArg = 0,
    kRCmd = 1,
    kRResp0 = 2,
    kRStatus = 6,
    kRError = 7,
    kRControl = 8,
    kRDivider = 9,
    kRTimeout = 10,
    kRData = 11,
    kRPtr = 12
};

/* Bits de STATUS, CONTROL e CMD */
enum {
    kStCmdBusy = 1u << 0,
    kStDataBusy = 1u << 1,
    kStCmdDone = 1u << 2,
    kStDataDone = 1u << 3,
    kCtlClkEnable = 1u << 0,
    kCtlWideBus = 1u << 1,
    kCtlAbort = 1u << 8,
    kRspNone = 0u << 6,
    kRspR1 = 1u << 6,
    kRspR3 = 2u << 6,
    kRspR2 = 3u << 6,
    kCmdWaitBusy = 1u << 8,
    kCmdDataEn = 1u << 9,
    kErrCmdTimeout = 1u << 0,
    kErrAll = 0x3FFu
};

/* Clock do nucleo (clocks.core do platform.yaml) e divisores: SD_CLK = clock /
 * (2 * (divisor + 1)) */
#ifndef DOOM_SD_CLOCK_HZ
/* Frequência do clock do controlador do cartão, em Hz. */
#define DOOM_SD_CLOCK_HZ 100000000u
#endif
#ifndef DOOM_SD_DIVIDER
/* Divisor do clock do cartão em operação normal. */
#define DOOM_SD_DIVIDER 1u /* 25 MHz, o maximo do modo de velocidade padrao */
#endif
/* Divisor do clock durante a inicialização do cartão. */
#define INIT_DIVIDER \
    ((DOOM_SD_CLOCK_HZ + 799999u) / 800000u - 1u) /* 400 kHz ou menos */
#define BLOCK_WORDS 128u
/* Tentativas de leitura de um setor antes de desistir. */
#define READ_TRIES 3
/* Tempo máximo de espera por um comando, em microssegundos. */
#define CMD_TIMEOUT_US 200000u
/* Tempo máximo de espera por dados, em microssegundos. */
#define DATA_TIMEOUT_US 500000u
/* Tempo máximo de espera pelo cartão ficar pronto, em microssegundos. */
#define READY_TIMEOUT_US 1200000u
/* Número de setores guardados na cache de leitura. */
#define CACHE_SECTORS 8u
/* Marca de setor ausente da cache. */
#define NO_SECTOR 0xFFFFFFFFu

#ifdef DOOM_SD_HOST_TEST
uint32_t (*doom_sd_hw_read)(uint32_t reg);
void (*doom_sd_hw_write)(uint32_t reg, uint32_t value);
uint32_t (*doom_sd_hw_now_us)(void);
void (*doom_sd_hw_delay_us)(uint32_t us);
/* Janela de memória que substitui o cartão no teste no computador. */
uint8_t* doom_sd_host_window;
/* Endereço virtual da janela do teste no computador. */
uint32_t doom_sd_host_window_addr;

/* Lê um registrador do controlador no teste no computador. */
#define REG_RD(r) doom_sd_hw_read(r)
/* Escreve um registrador do controlador no teste no computador. */
#define REG_WR(r, v) doom_sd_hw_write((r), (v))
/* Relógio em microssegundos do teste no computador. */
#define NOW_US() doom_sd_hw_now_us()
/* Espera em microssegundos do teste no computador. */
#define DELAY_US(us) doom_sd_hw_delay_us(us)
/* Ponteiro de destino traduzido para a janela do teste. */
#define DEST_PTR(addr) \
    (doom_sd_host_window + ((addr) - doom_sd_host_window_addr))
#else
#include "memory_map.h"

/* O memory_map.h da plataforma doom so traz o SD depois que a plataforma o liga
 * (platform.yaml, SD: base 0x80008000) */
#ifndef RV32_SD_BASE
/* Base dos registradores do controlador do cartão. */
#define RV32_SD_BASE 0x80008000u
#endif

/* Lê um registrador do controlador do cartão. */
#define REG_RD(r) (*(volatile uint32_t*)(RV32_SD_BASE + 4u * (r)))
/* Escreve um registrador do controlador do cartão. */
#define REG_WR(r, v) (*(volatile uint32_t*)(RV32_SD_BASE + 4u * (r)) = (v))
/* mtime do CLINT conta a 1 MHz (interrupts.mtime_hz): a palavra baixa e o
 * relogio em microssegundos */
#define NOW_US() (*(volatile uint32_t*)RV32_MTIME)
/* Espera em microssegundos pelo relógio do jogo. */
#define DELAY_US(us) delay_us(us)
/* Ponteiro de destino: o endereço é o da SDRAM. */
#define DEST_PTR(addr) ((uint8_t*)(uintptr_t)(addr))

/* Palavras que dizem "a imagem deste cartao ja foi copiada" (magia, CRC-32 e
 * tamanho), na ultima pagina da SDRAM */
#ifndef DOOM_SD_MARK_ADDR
/* Endereço da marca de diagnóstico na SDRAM. */
#define DOOM_SD_MARK_ADDR 0x43BFF800u
#endif
/* Valor da marca de diagnóstico. */
#define DOOM_SD_MARK_MAGIC 0x444F4B31u
/* Palavra da marca de diagnóstico na SDRAM. */
#define SDRAM_MARK ((volatile uint32_t*)(uintptr_t)DOOM_SD_MARK_ADDR)

/* Espera us microssegundos pelo mtime */
static void delay_us(uint32_t us) {
    uint32_t start = NOW_US();

    while ((uint32_t)(NOW_US() - start) < us) {
    }
}
#endif

/* Estatísticas de uso do cartão. */
static struct DoomSdStats stats;
/* Endereço relativo do cartão (RCA) depois da inicialização. */
static uint32_t card_rca;
#ifdef DOOM_SD_FATFS
/* Capacidade do cartão, em setores. */
static uint32_t card_sectors;
#endif
/* Diz se o cartão foi inicializado. */
static int card_ready;
/* Setor guardado em cada linha da cache de leitura. */
static uint32_t cache_tag[CACHE_SECTORS];
/* Dados de cada linha da cache de leitura. */
static uint32_t cache_data[CACHE_SECTORS][BLOCK_WORDS];
/* Tabela do CRC-32. */
static uint32_t crc_table[256];
/* Diz se a tabela do CRC-32 já foi montada. */
static int crc_ready;

/* ------------------------------------------------------------------------------------------------------------
 */
/* CRC-32 */
/* ------------------------------------------------------------------------------------------------------------
 */

/* Monta a tabela do CRC-32 IEEE (polinomio refletido 0xEDB88320) na primeira
 * chamada */
static void CrcInit(void) {
    for (uint32_t i = 0; i < 256u; i++) {
        uint32_t c = i;

        for (int k = 0; k < 8; k++) {
            c = (c & 1u) ? (c >> 1) ^ 0xEDB88320u : c >> 1;
        }
        crc_table[i] = c;
    }
    crc_ready = 1;
}

/* Calcula o CRC-32 de len bytes, continuando de crc. */
uint32_t DoomSdCrc32(uint32_t crc, const void* buf, size_t len) {
    const uint8_t* p = buf;

    if (!crc_ready) {
        CrcInit();
    }
    crc = ~crc;
    while (len-- > 0) {
        crc = (crc >> 8) ^ crc_table[(crc ^ *p++) & 0xFFu];
    }
    return ~crc;
}

/* ------------------------------------------------------------------------------------------------------------
 */
/* Comandos */
/* ------------------------------------------------------------------------------------------------------------
 */

/* Le o STATUS ate os bits de `mask` valerem 1; o relogio so e lido a cada 64
 * consultas. 0 se chegaram, -1 no prazo */
static int WaitStatus(uint32_t mask, uint32_t timeout_us) {
    uint32_t start = NOW_US();
    uint32_t polls = 0;

    for (;;) {
        if ((REG_RD(kRStatus) & mask) == mask) {
            return 0;
        }
        if ((++polls & 63u) == 0u &&
            (uint32_t)(NOW_US() - start) > timeout_us) {
            return -1;
        }
    }
}

/* Interrompe o comando e a transferencia em andamento e limpa marcas e erros,
 * mantendo o resto do CONTROL */
static void EngineAbort(void) {
    uint32_t control = REG_RD(kRControl) & 0x1Fu;

    REG_WR(kRControl, control | kCtlAbort);
    REG_WR(kRError, kErrAll);
    REG_WR(kRStatus, kStCmdDone | kStDataDone);
}

/* Le e limpa ERROR e as marcas de fim; devolve os erros */
static uint32_t TakeErrors(void) {
    uint32_t errors = REG_RD(kRError);

    REG_WR(kRError, errors);
    REG_WR(kRStatus, kStCmdDone | kStDataDone);
    return errors;
}

/* Envia um comando e espera o fim. Devolve 0, kDoomSdNoCard (sem resposta) ou
 * kDoomSdIo */
static int SendCmd(uint32_t index, uint32_t argument, uint32_t flags) {
    uint32_t errors;

    REG_WR(kRArg, argument);
    REG_WR(kRCmd, index | flags);
    if (WaitStatus(kStCmdDone, CMD_TIMEOUT_US) != 0) {
        EngineAbort();
        return kDoomSdIo;
    }
    errors = TakeErrors();
    if ((errors & kErrCmdTimeout) != 0u) {
        return kDoomSdNoCard;
    }
    return errors == 0u ? 0 : kDoomSdIo;
}

/* CMD55 e depois o comando de aplicacao */
static int SendAcmd(uint32_t index, uint32_t argument, uint32_t flags) {
    int status = SendCmd(55, card_rca << 16, kRspR1);

    return status != 0 ? status : SendCmd(index, argument, flags);
}

#ifdef DOOM_SD_FATFS
/*
 * CMD9 (SEND_CSD) no estado stand-by, antes do CMD7: guarda a capacidade em
 * setores. Para o CSD versao 2 (SDHC e SDXC), C_SIZE sao os bits 69 a 48, ou
 * seja os bits 29 a 8 de RESP1, e a capacidade e (C_SIZE + 1) * 1024 setores.
 * Falha aqui nao impede o uso do cartao: a capacidade fica em 0 (desconhecida)
 * e so o disk_ioctl do FatFs a repete.
 */
static void ReadCsd(void) {
    card_sectors = 0;
    if (SendCmd(9, card_rca << 16, kRspR2) == 0 &&
        ((REG_RD(kRResp0 + 3) >> 22) & 3u) == 1u) {
        card_sectors = (((REG_RD(kRResp0 + 1) >> 8) & 0x3FFFFFu) + 1u) * 1024u;
    }
}

/* Capacidade do cartão, em setores. */
uint32_t DoomSdSectorCount(void) { return card_sectors; }

/* Diz se o cartão está pronto para leitura. */
int DoomSdIsReady(void) { return card_ready; }

/* Relógio atual, em microssegundos. */
uint32_t DoomSdNowUs(void) { return NOW_US(); }

/* Soma elapsed_us ao tempo gasto nas leituras do cartão. */
void DoomSdAccount(uint32_t elapsed_us) {
    stats.read_calls++;
    stats.wait_us += elapsed_us;
    if (elapsed_us > stats.max_read_us) {
        stats.max_read_us = elapsed_us;
    }
}
#endif /* DOOM_SD_FATFS (CSD e ganchos do doom_diskio.c) */

/* Inicializa o cartão e devolve um código de DoomSdStatus. */
int DoomSdInit(void) {
    uint32_t ocr = 0;
    uint32_t start;
    int status;

    card_ready = 0;
    card_rca = 0;
#ifdef DOOM_SD_FATFS
    card_sectors = 0;
#endif
    for (uint32_t i = 0; i < CACHE_SECTORS; i++) {
        cache_tag[i] = NO_SECTOR;
    }
    EngineAbort();
    REG_WR(kRControl, 0);
    REG_WR(kRDivider, INIT_DIVIDER);
    /* Pelo menos 74 clocks com CMD em 1 e 1 ms antes do CMD0: 2 ms a 400 kHz
     * sao 800 clocks */
    REG_WR(kRControl, kCtlClkEnable);
    DELAY_US(2000u);
    REG_WR(kRControl, 0);
    if (WaitStatus(0u, 1u) != 0 || SendCmd(0, 0, kRspNone) == kDoomSdIo) {
        return kDoomSdIo;
    }
    status = SendCmd(8, 0x1AAu, kRspR1);
    if (status != 0) {
        return status == kDoomSdNoCard ? kDoomSdNoCard : kDoomSdIo;
    }
    if ((REG_RD(kRResp0) & 0xFFFu) != 0x1AAu) {
        return kDoomSdUnsupported;
    }
    start = NOW_US();
    do {
        status = SendAcmd(41, 0x40FF8000u, kRspR3);
        if (status != 0) {
            return status;
        }
        ocr = REG_RD(kRResp0);
        if ((ocr & 0x80000000u) == 0u) {
            DELAY_US(5000u);
        }
    } while ((ocr & 0x80000000u) == 0u &&
             (uint32_t)(NOW_US() - start) < READY_TIMEOUT_US);
    if ((ocr & 0x80000000u) == 0u) {
        return kDoomSdIo;
    }
    if ((ocr & 0x40000000u) == 0u) {
        return kDoomSdUnsupported;
    }
    if ((status = SendCmd(2, 0, kRspR2)) != 0 ||
        (status = SendCmd(3, 0, kRspR1)) != 0) {
        return status;
    }
    card_rca = REG_RD(kRResp0) >> 16;
#ifdef DOOM_SD_FATFS
    ReadCsd(); /* so na forma FatFs: o build cru nao fala CMD9 e fica identico
                */
#endif
    status = SendCmd(7, card_rca << 16, kRspR1 | kCmdWaitBusy);
    if (status == 0) {
        status = SendAcmd(6, 2u, kRspR1);
    }
    if (status != 0) {
        return status;
    }
    REG_WR(kRControl, kCtlWideBus);
    REG_WR(kRDivider, DOOM_SD_DIVIDER);
    REG_WR(kRTimeout, 5000000u); /* 0,2 s a 25 MHz */
    card_ready = 1;
    return kDoomSdOk;
}

/* ------------------------------------------------------------------------------------------------------------
 */
/* Blocos */
/* ------------------------------------------------------------------------------------------------------------
 */

/* Uma tentativa de CMD17 do setor, com a copia das 128 palavras do buffer do
 * periferico para dst */
static int ReadBlockOnce(uint32_t sector, uint32_t* dst) {
    REG_WR(kRArg, sector);
    REG_WR(kRCmd, 17u | kRspR1 | kCmdDataEn);
    if (WaitStatus(kStCmdDone | kStDataDone, DATA_TIMEOUT_US) != 0) {
        EngineAbort();
        return kDoomSdIo;
    }
    if (TakeErrors() != 0u) {
        return kDoomSdIo;
    }
    REG_WR(kRPtr, 0);
    for (uint32_t i = 0; i < BLOCK_WORDS; i += 4u) {
        uint32_t a = REG_RD(kRData);
        uint32_t b = REG_RD(kRData);
        uint32_t c = REG_RD(kRData);
        uint32_t d = REG_RD(kRData);

        dst[i] = a;
        dst[i + 1u] = b;
        dst[i + 2u] = c;
        dst[i + 3u] = d;
    }
    return kDoomSdOk;
}

void (*doom_sd_progress_cb)(uint32_t blocks);

/* Número de blocos lidos do cartão até agora. */
uint32_t DoomSdBlocksRead(void) { return stats.blocks; }

/* Lê um setor do cartão para dst e devolve um código de DoomSdStatus. */
int DoomSdReadBlock(uint32_t sector, void* dst) {
    int status = kDoomSdIo;

    if (!card_ready) {
        return kDoomSdNoCard;
    }
    for (int attempt = 0; attempt < READ_TRIES; attempt++) {
        status = ReadBlockOnce(sector, dst);
        if (status == kDoomSdOk) {
            stats.blocks++;
            if (doom_sd_progress_cb != NULL) {
                doom_sd_progress_cb(stats.blocks);
            }
            return status;
        }
        stats.retries++;
    }
    return status;
}

/* Lê bytes a partir de um deslocamento de uma região do cartão. */
size_t DoomSdReadBytes(uint32_t base_sector, uint32_t offset, void* dst,
                       size_t len) {
    uint8_t* out = dst;
    size_t done = 0;
    uint32_t sector = base_sector + offset / DOOM_SD_SECTOR_BYTES;
    uint32_t skip = offset % DOOM_SD_SECTOR_BYTES;
    uint32_t t0 = NOW_US();
    uint32_t elapsed;

    stats.read_calls++;
    while (done < len) {
        size_t chunk = DOOM_SD_SECTOR_BYTES - skip;

        if (chunk > len - done) {
            chunk = len - done;
        }
        if (chunk == DOOM_SD_SECTOR_BYTES && ((uintptr_t)out & 3u) == 0u) {
            /* Setor inteiro em endereco alinhado: direto para o destino, sem
             * passar pela cache */
            if (DoomSdReadBlock(sector, out) != kDoomSdOk) {
                break;
            }
        } else {
            uint32_t slot = sector & (CACHE_SECTORS - 1u);

            if (cache_tag[slot] == sector) {
                stats.cache_hits++;
            } else {
                cache_tag[slot] = NO_SECTOR;
                if (DoomSdReadBlock(sector, cache_data[slot]) != kDoomSdOk) {
                    break;
                }
                cache_tag[slot] = sector;
            }
            memcpy(out, (const uint8_t*)cache_data[slot] + skip, chunk);
        }
        out += chunk;
        done += chunk;
        skip = 0;
        sector++;
    }
    elapsed = (uint32_t)(NOW_US() - t0);
    stats.wait_us += elapsed;
    if (elapsed > stats.max_read_us) {
        stats.max_read_us = elapsed;
    }
    return done;
}

/* Estatísticas de uso do cartão. */
const struct DoomSdStats* DoomSdStats(void) { return &stats; }

/* Texto curto em português do código de DoomSdStatus. */
const char* DoomSdStatusText(int status) {
    switch (status) {
        case kDoomSdOk:
            return "ok";
        case kDoomSdNoCard:
            return "sem cartao";
        case kDoomSdUnsupported:
            return "cartao nao suportado (so SDHC e SDXC)";
        case kDoomSdIo:
            return "erro de leitura";
        case kDoomSdBadHeader:
            return "cabecalho ou indice invalido";
        case kDoomSdBadCrc:
            return "CRC-32 do payload nao confere";
        case kDoomSdMismatch:
            return "imagem do cartao diferente da do build";
#ifdef DOOM_SD_FATFS
        case kDoomSdNoFs:
            return "cartao sem FAT32 ou sem WADs";
#endif
        default:
            return "erro desconhecido";
    }
}

/* ------------------------------------------------------------------------------------------------------------
 */
/* Cabecalho e indice */
/* ------------------------------------------------------------------------------------------------------------
 */

/* Campos do cabecalho, ja lidos */
struct Header {
    uint16_t flags;
    uint32_t count;
    uint32_t index_sectors;
    uint32_t payload_sector;
    uint32_t payload_size;
    uint32_t dest_addr;
    uint32_t payload_crc;
    uint32_t index_crc;
};

/* Le um inteiro de 32 bits em little endian de qualquer endereco */
static uint32_t Le32(const uint8_t* p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

/* Le e confere o cabecalho do setor DOOM_SD_HEADER_SECTOR */
static int ReadHeader(struct Header* h) {
    static uint32_t words[BLOCK_WORDS];
    const uint8_t* b = (const uint8_t*)words;
    int status = DoomSdReadBlock(DOOM_SD_HEADER_SECTOR, words);

    if (status != kDoomSdOk) {
        return status;
    }
    if (Le32(b) != DOOM_SD_MAGIC0 || Le32(b + 4) != DOOM_SD_MAGIC1 ||
        (uint16_t)(b[8] | (b[9] << 8)) != DOOM_SD_VERSION ||
        DoomSdCrc32(0, b, 508) != Le32(b + 508)) {
        return kDoomSdBadHeader;
    }
    h->flags = (uint16_t)(b[10] | (b[11] << 8));
    h->count = Le32(b + 12);
    h->index_sectors = Le32(b + 16);
    h->payload_sector = Le32(b + 20);
    h->payload_size = Le32(b + 24);
    h->dest_addr = Le32(b + 28);
    h->payload_crc = Le32(b + 32);
    h->index_crc = Le32(b + 36);
    return kDoomSdOk;
}

/* Copia o payload do cartão para a SDRAM e confere o CRC-32. */
int DoomSdLoadImage(uint32_t expect_addr, uint32_t expect_size) {
    struct Header h;
    uint8_t* dest;
    uint32_t crc = 0;
    uint32_t full = 0;
    uint32_t next_report = 4u << 20;
    int status = ReadHeader(&h);

    if (status != kDoomSdOk) {
        return status;
    }
    if ((h.flags & DOOM_SD_FLAG_PAYLOAD) == 0u || h.dest_addr != expect_addr ||
        h.payload_size != expect_size) {
        return kDoomSdMismatch;
    }
#ifndef DOOM_SD_HOST_TEST
    /* Reinicio do jogo (Quit Game, fim por erro): a imagem copiada antes
     * continua na SDRAM, nao copia de novo */
    if (SDRAM_MARK[0] == DOOM_SD_MARK_MAGIC && SDRAM_MARK[1] == h.payload_crc &&
        SDRAM_MARK[2] == h.payload_size) {
        return kDoomSdOk;
    }
#endif
    dest = DEST_PTR(h.dest_addr);
    full = h.payload_size / DOOM_SD_SECTOR_BYTES;
    for (uint32_t s = 0; s < full; s++) {
        uint8_t* at = dest + (size_t)s * DOOM_SD_SECTOR_BYTES;

        status = DoomSdReadBlock(h.payload_sector + s, at);
        if (status != kDoomSdOk) {
            return status;
        }
        crc = DoomSdCrc32(crc, at, DOOM_SD_SECTOR_BYTES);
        if ((s + 1u) * DOOM_SD_SECTOR_BYTES >= next_report) {
            printf("[SD] %u KiB de %u KiB\n", (unsigned)(next_report >> 10),
                   (unsigned)(h.payload_size >> 10));
            next_report += 4u << 20;
        }
    }
    if (h.payload_size % DOOM_SD_SECTOR_BYTES != 0u) {
        size_t rest = h.payload_size % DOOM_SD_SECTOR_BYTES;
        uint8_t* at = dest + (size_t)full * DOOM_SD_SECTOR_BYTES;

        if (DoomSdReadBytes(h.payload_sector + full, 0, at, rest) != rest) {
            return kDoomSdIo;
        }
        crc = DoomSdCrc32(crc, at, rest);
    }
    if (crc != h.payload_crc) {
        return kDoomSdBadCrc;
    }
#ifndef DOOM_SD_HOST_TEST
    SDRAM_MARK[0] = DOOM_SD_MARK_MAGIC;
    SDRAM_MARK[1] = h.payload_crc;
    SDRAM_MARK[2] = h.payload_size;
#endif
    return kDoomSdOk;
}

/* ------------------------------------------------------------------------------------------------------------
 */
/* Tabelas dinamicas (DOOM_SD_DEMAND) */
/* ------------------------------------------------------------------------------------------------------------
 */

#ifdef DOOM_SD_DEMAND

/* Contadores das tabelas dinâmicas. */
struct DoomDynTables doom_dyn;
/* Tabela dinâmica de WADs. */
struct DoomWadEntry doom_dyn_wad_table[DOOM_SD_MAX_WADS];
/* Jogos dinâmicos do menu. */
struct DoomMenuGame doom_dyn_games[DOOM_SD_MAX_WADS + 1];
/* Fases dinâmicas do Master Levels. */
struct DoomMenuMaster doom_dyn_masters[DOOM_SD_MAX_WADS];

/* Diz se as WADs estão no cartão e não na SDRAM. */
static int wads_on_card;
#ifndef DOOM_SD_FATFS
/* Nomes dos arquivos das WADs lidos do índice. */
static char names[DOOM_SD_MAX_WADS][16];
/* Títulos dos jogos lidos do índice. */
static char titles[DOOM_SD_MAX_WADS][32];
/* Subtítulos dos jogos lidos do índice. */
static char subtitles[DOOM_SD_MAX_WADS][48];
/* Buffer do índice lido do cartão. */
static uint8_t index_buf[DOOM_SD_MAX_WADS * DOOM_SD_ENTRY_BYTES]
    __attribute__((aligned(4)));
#endif

/* Diz se as WADs estão no cartão. */
int DoomSdWadsOnCard(void) { return wads_on_card; }

#ifndef DOOM_SD_FATFS
/* Copia uma cadeia de ate cap-1 caracteres, sempre terminada em zero */
static void CopyText(char* dst, const uint8_t* src, size_t cap) {
    size_t i = 0;

    for (; i + 1u < cap && src[i] != 0u; i++) {
        dst[i] = (char)src[i];
    }
    dst[i] = '\0';
}
#endif

/* Copia a tabela fixa do build para as tabelas dinâmicas. */
void DoomSdUseStaticTable(void) {
    wads_on_card = 0;
    doom_dyn.wad_count = kDoomWadCountStatic;
    for (int i = 0; i < kDoomWadCountStatic; i++) {
        doom_dyn_wad_table[i] = kDoomWadTableStatic[i];
    }
    doom_dyn.game_count = kDoomMenuGameCountStatic;
    for (int i = 0; i < kDoomMenuGameCountStatic; i++) {
        doom_dyn_games[i] = kDoomMenuGamesStatic[i];
    }
    doom_dyn.master_index = kDoomMenuMasterIndexStatic;
    doom_dyn.master_iwad = kDoomMenuMasterIwadStatic;
    doom_dyn.master_count = kDoomMenuMasterCountStatic;
    for (int i = 0; i < kDoomMenuMasterCountStatic; i++) {
        doom_dyn_masters[i] = kDoomMenuMastersStatic[i];
    }
}

#ifndef DOOM_SD_FATFS
/* Lê o cabeçalho e o índice do cartão e monta as tabelas dinâmicas. */
int DoomSdLoadIndex(void) {
    struct Header h;
    int status = ReadHeader(&h);
    int games = 0;
    int masters = 0;
    int doom2 = -1;

    if (status != kDoomSdOk) {
        return status;
    }
    if (h.count == 0u || h.count > DOOM_SD_MAX_WADS ||
        h.index_sectors != (h.count + 3u) / 4u) {
        return kDoomSdBadHeader;
    }
    for (uint32_t s = 0; s < h.index_sectors; s++) {
        static uint32_t sector_words[BLOCK_WORDS];

        status = DoomSdReadBlock(DOOM_SD_HEADER_SECTOR + 1u + s, sector_words);
        if (status != kDoomSdOk) {
            return status;
        }
        memcpy(index_buf + (size_t)s * DOOM_SD_SECTOR_BYTES, sector_words,
               DOOM_SD_SECTOR_BYTES);
    }
    /* O CRC-32 do indice cobre as entradas, preenchidas com zero ate o fim do
     * ultimo setor */
    {
        uint32_t crc = DoomSdCrc32(
            0, index_buf, (size_t)h.index_sectors * DOOM_SD_SECTOR_BYTES);

        if (crc != h.index_crc) {
            return kDoomSdBadHeader;
        }
    }
    for (uint32_t i = 0; i < h.count; i++) {
        const uint8_t* e = index_buf + (size_t)i * DOOM_SD_ENTRY_BYTES;

        CopyText(names[i], e, sizeof(names[i]));
        CopyText(titles[i], e + 16, sizeof(titles[i]));
        CopyText(subtitles[i], e + 48, sizeof(subtitles[i]));
        doom_dyn_wad_table[i].name = names[i];
        doom_dyn_wad_table[i].addr = Le32(e + 96);
        doom_dyn_wad_table[i].size = Le32(e + 100);
        if (e[108] == 0u) {
            doom_dyn_games[games].title = titles[i];
            doom_dyn_games[games].subtitle = subtitles[i];
            doom_dyn_games[games].iwad = (int)i;
            games++;
            if (strcmp(names[i], "doom2.wad") == 0) {
                doom2 = (int)i;
            }
        } else {
            doom_dyn_masters[masters].title = titles[i];
            doom_dyn_masters[masters].wad = (int)i;
            doom_dyn_masters[masters].map = e[109];
            masters++;
        }
    }
    doom_dyn.master_index = -1;
    doom_dyn.master_iwad = -1;
    if (masters > 0 && doom2 >= 0) {
        doom_dyn_games[games].title = "MASTER LEVELS";
        doom_dyn_games[games].subtitle = "20 EXTRA LEVELS FOR DOOM II";
        doom_dyn_games[games].iwad = -1;
        doom_dyn.master_index = games;
        doom_dyn.master_iwad = doom2;
        games++;
    }
    if (games == 0) {
        return kDoomSdBadHeader;
    }
    doom_dyn.wad_count = (int)h.count;
    doom_dyn.game_count = games;
    doom_dyn.master_count = doom2 >= 0 ? masters : 0;
    wads_on_card = 1;
    return kDoomSdOk;
}

#endif /* DOOM_SD_FATFS */

#ifdef DOOM_SD_FATFS
/* Registra se as WADs estão no cartão. */
void DoomSdSetOnCard(int on_card) { wads_on_card = on_card; }
#endif

#endif /* DOOM_SD_DEMAND */
