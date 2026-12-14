# Modos do cartão microSD

🌐 [Português](MODOS-DO-CARTAO.md) · [English](../en/SDCARD-MODES.md)

Este documento descreve as duas formas de ler as WADs, os arquivos de dados dos jogos, direto do cartão microSD.

## 1. Como escolher os jogos e o modo

Com `SD=demand ONDEMAND=1` as WADs ficam só no cartão, e o jogo lê cada bloco de dados (lump) quando precisa, sem copiar as WADs para a SDRAM. A variável `SDFS` diz como o cartão está organizado e vale em `build.py` e em `scripts/image.py`. A escolha dos jogos com `WAD_SET` está em [PLACA.md](PLACA.md), seção 11.1.

| `SDFS` | Nome | Cartão | Quem prepara |
| :--- | :--- | :--- | :--- |
| `raw` (padrão) | `sdcard_direct_mapped` | O arquivo `wads.bin` gravado cru a partir de um setor fixo, sem sistema de arquivos | `scripts/wads.py` empacota e `scripts/sdwrite.py` grava |
| `fatfs` | `sdcard_FatFs` | Um FAT32 comum, com as WADs como arquivos | O explorador de arquivos do sistema |

## 2. Cartão cru (`SDFS=raw`)

```bash
PLATFORM_DIR=platform_doom WAD_DIR=/caminho/das/wads WAD_SET="doom doom2 plutonia tnt master" \
  MENU=1 VIDEO=1 INTERACTIVE=1 SD=demand ONDEMAND=1 uv run scripts/image.py
uv run --no-project scripts/sdwrite.py --target /dev/mmcblk0
```

Num cartão que já tem partição, o `sdwrite.py` recusa a gravação e pede `--destroy-existing`. Essa opção zera a tabela de partições, então o cartão deixa de ser um FAT32. O jogo acha o setor de cada WAD pelo índice gravado no cartão.

## 3. Cartão FAT32 (`SDFS=fatfs`)

```bash
uv run fetch.py
PLATFORM_DIR=platform_doom SDFS=fatfs MENU=1 VIDEO=1 INTERACTIVE=1 SD=demand ONDEMAND=1 uv run scripts/image.py
```

Esta forma não pede `WAD_DIR`, `wads.py` nem `sdwrite.py`. O `fetch.py` baixa a biblioteca FatFs R0.15a do site do autor (ChaN), com o SHA-256 conferido, e o `build.py` a compila junto do jogo.

A formatação e a cópia das WADs estão em [CARTAO-FATFS.md](CARTAO-FATFS.md). Use cluster de 32 KB ou maior, que é o padrão dos cartões de 32 GB em diante. No Master Levels, a pasta pode ser `MASTER` ou `MASTER/WADS`.

O menu mostra só o que achar no cartão. Os nomes são do formato 8.3, sem diferença entre maiúsculas e minúsculas. O `DOOM2.MAP` do cartão diz em qual mapa do DOOM II entra cada fase do Master Levels. Sem o arquivo, vale a tabela embutida no jogo, igual à do pacote original.

## 4. Comparação das duas formas

| Item | Cru | FatFs |
| :--- | :--- | :--- |
| Preparar o cartão | Empacotar e gravar com script, com o cartão dedicado ao jogo | Copiar arquivos; o cartão continua servindo para outros usos |
| Trocar ou acrescentar uma WAD | Regravar o `wads.bin` inteiro | Copiar ou apagar o arquivo |
| Rebuild ao mudar as WADs | Sim, porque a tabela vai na imagem | Não |
| Código na imagem | Referência | Cerca de 16 KB a mais, do FatFs e da camada de disco |
| Memória de dados (bss) | Referência | Cerca de 2 KB a menos |
| Blocos por lump de $n$ bytes | $\lceil n/512 \rceil$ mais um | O mesmo, mais cerca de um bloco da tabela FAT por arquivo aberto a cada 128 clusters |
| Abrir uma WAD | Nenhum bloco | Cerca de 4 blocos para uma WAD de 12 MB com cluster de 32 KB |
| Leituras pequenas alternando entre setores distantes | Cache de 8 setores | Um setor por arquivo aberto, com mais releituras |

## 5. A biblioteca FatFs

O FatFs é do ChaN e tem licença permissiva própria, de uso livre em projetos comerciais e abertos, que pede manter o aviso de copyright no código-fonte. O texto fica em `fatfs/LICENSE.txt` depois do `fetch.py`, e a biblioteca não é versionada neste repositório.

A configuração do jogo é `port/ffconf.h`.

| Opção | Valor |
| :--- | :--- |
| Acesso | Somente leitura |
| Sistema de arquivos | FAT, sem exFAT |
| Nomes | Formato 8.3 |
| Unidades e relógio | Uma unidade, sem relógio |
| `FF_USE_FASTSEEK` | Ligado; o mapa de clusters faz o `f_lseek` não depender do tamanho da WAD |

---

Copyright 2026 Insper. Licenciado sob a [Apache License, Version 2.0](../../LICENSE).
