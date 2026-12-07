/*
 * SPDX-License-Identifier: Apache-2.0
 *
 * Cabeçalhos do FatFs para a camada de disco da porta, na ordem que o FatFs
 * exige: o diskio.h usa BYTE, LBA_t e UINT, que só o ff.h define, e ele não
 * inclui o ff.h. Incluir este arquivo no lugar dos dois mantém a ordem
 * alfabética dos #include sem depender de qual vem primeiro.
 */

#ifndef DOOM_DISKIO_H
#define DOOM_DISKIO_H

#include "ff.h"

/* O diskio.h vem depois do ff.h, que lhe dá os tipos. */
#include "diskio.h"

#endif /* DOOM_DISKIO_H */
