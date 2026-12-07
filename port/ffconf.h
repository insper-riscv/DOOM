/*
 * Configuracao do FatFs R0.15a (ChaN, http://elm-chan.org/fsw/ff/) para o DOOM
 * do Insper-RISC-V (SDFS=fatfs). Mesmos nomes e revisao do ffconf.h da
 * distribuicao; so os valores mudam. O build usa este arquivo no lugar do
 * original (o fetch.py nao copia o ffconf.h do FatFs). O FatFs tem licenca
 * permissiva (ver README, secao do FatFs).
 *
 * Somente leitura, FAT32, nomes 8.3, uma unidade, sem relogio, com o mapa de
 * clusters (CLMT) para f_lseek rapido.
 */

#ifndef FFCONF_DEF
/* Revisão do FatFs para a qual esta configuração vale. */
#define FFCONF_DEF 5380

/* Compila só a leitura: o cartão nunca é alterado. */
#define FF_FS_READONLY                                                       \
    1 /* sem f_write, f_mkdir etc.: menos codigo e o cartao nunca e alterado \
       */
/* Mantém f_stat, f_readdir e f_lseek. */
#define FF_FS_MINIMIZE 0 /* f_stat, f_readdir e f_lseek ficam */
/* Desliga f_findfirst e f_findnext. */
#define FF_USE_FIND 0
/* Desliga f_mkfs. */
#define FF_USE_MKFS 0
/* Liga a tabela de mapeamento de f_lseek, que evita percorrer a FAT. */
#define FF_USE_FASTSEEK \
    1 /* CLMT: f_lseek em arquivo de 18 MB sem percorrer a FAT */
/* Desliga f_expand. */
#define FF_USE_EXPAND 0
/* Desliga f_chmod e f_utime. */
#define FF_USE_CHMOD 0
/* Desliga f_getlabel e f_setlabel. */
#define FF_USE_LABEL 0
/* Desliga f_forward. */
#define FF_USE_FORWARD 0
/* Desliga as funções de texto, como f_gets. */
#define FF_USE_STRFUNC 0
/* Desliga o formato de inteiros de 64 bits no f_printf. */
#define FF_PRINT_LLI 0
/* Desliga o formato de ponto flutuante no f_printf. */
#define FF_PRINT_FLOAT 0
/* Codificação do texto das funções de string. */
#define FF_STRF_ENCODE 3

/* Página de código dos nomes curtos. */
#define FF_CODE_PAGE 437
/* Liga nomes longos com buffer na pilha. */
#define FF_USE_LFN                                                           \
    0 /* nomes 8.3: DOOM.WAD, DOOM2.WAD, PLUTONIA.WAD, TNT.WAD e as fases do \
         Master Levels */
#define FF_MAX_LFN 255
/* Codifica os nomes longos em ANSI/OEM. */
#define FF_LFN_UNICODE 0
/* Tamanho do buffer de nome longo. */
#define FF_LFN_BUF 255
/* Tamanho do buffer de nome curto. */
#define FF_SFN_BUF 12
/* Aceita só caminhos absolutos. */
#define FF_FS_RPATH 0 /* so caminhos absolutos */

/* Número de volumes lógicos. */
#define FF_VOLUMES 1
/* Identifica os volumes por número, sem nome. */
#define FF_STR_VOLUME_ID 0
/* Nome do volume, usado quando há identificador por texto. */
#define FF_VOLUME_STRS "SD"
/* Uma unidade lógica: a primeira partição do MBR ou o volume sem MBR. */
#define FF_MULTI_PARTITION                                                    \
    0 /* uma unidade logica: a primeira particao do MBR (ou o volume sem MBR) \
       */
#define FF_MIN_SS 512
/* Tamanho máximo do setor, em bytes. */
#define FF_MAX_SS 512
/* Desliga os endereços de setor de 64 bits. */
#define FF_LBA64 0
/* Menor tamanho de volume que usa a tabela GPT. */
#define FF_MIN_GPT 0x10000000
/* Desliga o comando de descarte de setores. */
#define FF_USE_TRIM 0

/* Cada arquivo tem o seu buffer de setor. */
#define FF_FS_TINY                                                           \
    0 /* cada FIL leva o seu buffer de setor (leituras pequenas de lumps nao \
         disputam a janela da FAT) */
#define FF_FS_EXFAT 0
/* Sem relógio de tempo real: usa a data fixa abaixo. */
#define FF_FS_NORTC 1
/* Mês da data fixa. */
#define FF_NORTC_MON 1
/* Dia da data fixa. */
#define FF_NORTC_MDAY 1
/* Ano da data fixa. */
#define FF_NORTC_YEAR 2025
/* Usa as informações livres do FSINFO. */
#define FF_FS_NOFSINFO 0
/* Sem bloqueio de arquivos. */
#define FF_FS_LOCK 0
/* Sem reentrância: um único chamador. */
#define FF_FS_REENTRANT 0
/* Tempo máximo de espera do bloqueio, em ticks. */
#define FF_FS_TIMEOUT 1000

#endif
