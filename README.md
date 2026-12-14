# DOOM no Insper-RISC-V

🌐 [Português](README.md) · [English](README.en.md)

Porta do DOOM original (shareware, `doom1.wad`) para o processador RV32IM em pipeline do projeto [Insper-RISC-V](https://github.com/insper-riscv/Insper-RISC-V), na placa DE0-CV, com saída VGA e entrada por teclado PS/2.

## 1. O que este repositório contém

Só código escrito para este projeto, sob Apache 2.0.

| Item | Função |
| :--- | :--- |
| `fetch.py` | Baixa a `doomgeneric` no commit fixado e aplica os patches de `patches/`, baixa o FatFs R0.15a e o runtime da plataforma `doom` do Insper-RISC-V e, sem `--wad-dir`, baixa a `doom1.wad` shareware, conferindo o SHA-256 e o SHA-1 dela; com `--wad-dir PASTA` usa as suas WADs no lugar da shareware |
| `build.py` | Compila a porta para `rv32im` com `ilp32` no container `dev_tools`, nos alvos `spike`, `layout` e `board` |
| `run.sh` | Executa o `-timedemo demo1` no Spike e confere o CRC-32 do último quadro |
| `patches/` | `doomgeneric-speed.patch`, `doomgeneric-speed2.patch` e os `doomgeneric-speed3-*.patch`, que o `fetch.py` aplica à `doomgeneric` nessa ordem, a terceira série em ordem alfabética |
| `platform_doom/` | Runtime da plataforma `doom` (relógio, saída do Spike, mapa de memória e `stdio`), que `PLATFORM_DIR=platform_doom` usa |
| `port/` | Camada de plataforma (`DG_*`), backend de WAD em memória, runtime e linker script |
| `scripts/` | Funções comuns, o mapa da SDRAM (`layout.sh`), a imagem da placa (`image.py`), a gravação do jogo na placa (`load_flash.py`), a conferência do resultado (`check_result.py`), o benchmark (`benchmark/`), o estudo de caches (`cache_estudo/`), o teste de vídeo e teclado (`vp_test/`) e a simulação GHDL (`sim/`) |
| `docs/` | Documentação de build, instalação na placa, cartão microSD, benchmark, gabarito e demos pelo menu com teclas pelo JTAG, em `pt-br` e `en` |

## 2. Uso rápido

Requisitos no host: `git`, `curl`, `uv` e `docker`.

```bash
uv run fetch.py && uv run build.py && ./run.sh
```

O `build.py` e o `run.sh` executam dentro do container `ghcr.io/insper-riscv/dev_tools:latest`. A execução termina com `CRC-32 confere com o gabarito: 67371a4f`. Os detalhes estão em [docs/pt-br/BUILD.md](docs/pt-br/BUILD.md).

### 2.1. Os dois modos

A variável `MODE` escolhe como o jogo é montado. Ela só define padrões, e qualquer outra variável que você escrever vale sobre eles.

| Modo | Para quê | O que liga |
| :--- | :--- | :--- |
| `single` (padrão) | Uma só WAD, a `doom1.wad` shareware, para rodar o `-timedemo` e as demos, medir o tempo por quadro, depurar e otimizar | Nada além do alvo (`TARGET`); `MENU`, `SD`, `SDFS`, `ONDEMAND`, `MENU_AUTO` e `MENU_SCRIPT` dão erro com `MODE=single` escrito |
| `sd` | Todas as WADs no cartão microSD, com o menu de escolha, na placa | `TARGET=board`, `MENU=1`, `VIDEO=1`, `INTERACTIVE=1`, `SD=demand` e `ONDEMAND=1`; `SDFS=fatfs` escolhe o cartão FAT32 |

```bash
uv run build.py && ./run.sh                    # single no Spike
TARGET=layout MEASURE=1 uv run build.py        # single com o tempo por quadro
MODE=sd MENU=1 SDFS=fatfs uv run scripts/image.py   # sd, para a placa
```

O `build.py` e o `run.sh` do modo `single` no Spike rodam sem placa. A medição do tempo por quadro (`MEASURE=1`) existe nos alvos `layout` e `board`.

## 3. Escolher os jogos que vão para a SDRAM

Com o menu (`MENU=1`), a placa carrega as WADs que você escolher, e só elas aparecem no menu. A escolha é a variável `WAD_SET`, uma lista de jogos separados por espaço, na ordem em que aparecem. O padrão é `doom doom2 plutonia master`.

| Nome | Jogo | WAD procurada na pasta |
| :--- | :--- | :--- |
| `doom` | The Ultimate DOOM, 4 episódios | `doom.wad` |
| `doom2` | DOOM II | `doom2.wad` |
| `plutonia` | The Plutonia Experiment | `plutonia.wad` |
| `tnt` | TNT: Evilution | `tnt.wad` |
| `master` | Master Levels, 20 fases (usa o DOOM II como base) | As WADs da pasta `master`, com o `DOOM2.MAP` |

Aponte a pasta das suas WADs uma vez e monte a imagem com o `WAD_SET` desejado:

```bash
uv run fetch.py --wad-dir /caminho/das/wads
WAD_SET="doom doom2 tnt master" MENU=1 VIDEO=1 INTERACTIVE=1 uv run scripts/image.py
```

O `image.py` junta as WADs escolhidas em `build-board/wads.bin`, lista cada uma com o endereço e o SHA-256 e imprime o `load-ram` que as leva à SDRAM de uma vez. Para trocar de conjunto, rode o `image.py` de novo com outro `WAD_SET` e carregue a nova imagem. Nem todo conjunto cabe na placa, como explica a seção 4. O uso completo do menu está em [docs/pt-br/PLACA.md](docs/pt-br/PLACA.md), seção 11.

## 4. A placa

O alvo `board` do `build.py` gera o binário da plataforma `doom` do Insper-RISC-V. O console sai pela JTAG UART, o relógio vem do `doom_clock.c` da plataforma e a WAD é carregada na SDRAM por `riscv-tools load-ram`. `VIDEO=1` liga a saída VGA e `INTERACTIVE=1` liga o teclado PS/2 e o jogo completo; sem eles, o `-timedemo` deixa o resultado num bloco fixo da SDRAM, que o `dump-ram` lê. O mapa da SDRAM, os comandos e a conferência com o Spike estão em [docs/pt-br/PLACA.md](docs/pt-br/PLACA.md). Para instalar o jogo na placa, do `.sof` ao menu, siga [docs/pt-br/INSTALAR.md](docs/pt-br/INSTALAR.md).

```bash
uv run fetch.py && uv run scripts/image.py
```

### 4.1. A SDRAM de 64 MB e as WADs

A SDRAM da placa tem 64 MB, e as WADs dividem o espaço com a imagem do jogo, o framebuffer, um heap de 7 MB e a pilha. Sobram cerca de 49,5 MB para as WADs. Estes são os tamanhos das WADs originais v1.9:

| WAD | Tamanho |
| :--- | ---: |
| `doom.wad` (Ultimate DOOM) | 12,4 MB |
| `doom2.wad` | 14,6 MB |
| `plutonia.wad` | 17,4 MB |
| `tnt.wad` | 18,2 MB |
| Master Levels (as 20 fases juntas) | 3,8 MB |

Os quatro jogos juntos somam 62,6 MB e não cabem. Para colocar três, escreva os três no `WAD_SET` e some os tamanhos: o total tem de ficar abaixo de 49,5 MB. O `scripts/wads.py` faz essa conta e recusa o conjunto que passa, dizendo o que tirar.

| Escolha | Total |
| :--- | ---: |
| `doom doom2 plutonia master` (padrão) | 48,2 MB |
| `doom doom2 tnt master` | 49,0 MB |
| `doom plutonia tnt` | 48,0 MB |

O Master Levels usa o `doom2.wad` como base, então o `master` só entra junto do `doom2`. O padrão leva o Ultimate DOOM, o DOOM II, o Plutonia e as 20 fases do Master Levels.

### 4.2. O cartão microSD: duas formas de ler as WADs

Com `SD=demand ONDEMAND=1` as WADs ficam só no cartão microSD e o jogo as lê a cada lump, sem copiá-las para a SDRAM. A variável `SDFS` escolhe como o cartão está organizado, e as duas formas funcionam em `build.py` e em `scripts/image.py`.

| `SDFS` | Nome | Cartão | Quem prepara |
| :--- | :--- | :--- | :--- |
| `raw` (padrão) | `sdcard_direct_mapped` | O `wads.bin` gravado cru a partir de um setor fixo, sem sistema de arquivos | `scripts/wads.py` empacota e `scripts/sdwrite.py` grava |
| `fatfs` | `sdcard_FatFs` | Um FAT32 comum, com as WADs como arquivos | O explorador de arquivos do sistema, sem script |

#### 4.2.1. Cartão cru (`SDFS=raw`)

```bash
PLATFORM_DIR=platform_doom WAD_DIR=/caminho/das/wads WAD_SET="doom doom2 plutonia tnt master" \
  MENU=1 VIDEO=1 INTERACTIVE=1 SD=demand ONDEMAND=1 uv run scripts/image.py
uv run --no-project scripts/sdwrite.py --target /dev/mmcblk0
```

Num cartão que já tem partição, o `sdwrite.py` recusa a gravação e pede `--destroy-existing`, que zera a tabela de partições, então o cartão deixa de ser um FAT32. O cartão fica cru, e o jogo sabe o setor de cada WAD pelo índice gravado.

#### 4.2.2. Cartão FAT32 com o FatFs (`SDFS=fatfs`)

```bash
uv run fetch.py
PLATFORM_DIR=platform_doom SDFS=fatfs MENU=1 VIDEO=1 INTERACTIVE=1 SD=demand ONDEMAND=1 uv run scripts/image.py
```

Esta forma não pede `WAD_DIR`, `wads.py` nem `sdwrite.py`. O `fetch.py` baixa o FatFs R0.15a do site do autor (ChaN) com o SHA-256 conferido, e o `build.py` o compila junto do jogo. Prepare o cartão assim:

1. Formate o cartão em FAT32 (com ou sem tabela de partições MBR). Use cluster de 32 KB ou maior, que é o padrão dos cartões de 32 GB em diante e deixa a FAT curta.
2. Copie para a raiz as WADs que tiver, com estes nomes: `DOOM.WAD`, `DOOM2.WAD`, `PLUTONIA.WAD` e `TNT.WAD`.
3. Para o Master Levels, crie a pasta `MASTER` (ou `MASTER/WADS`), copie as fases (`ATTACK.WAD`, `CANYON.WAD` e as outras) e, se quiser, o `DOOM2.MAP` do pacote. O Master Levels só aparece no menu junto do `DOOM2.WAD`.

O menu mostra só o que achar no cartão. Nomes são 8.3 e sem diferenciar maiúsculas de minúsculas. O mapa em que cada fase do Master Levels entra no DOOM II vem do `DOOM2.MAP` do cartão; sem o arquivo, vale a tabela embutida no jogo, que é a do `DOOM2.MAP` do pacote original.

#### 4.2.3. Vantagens e custo

| | Cru | FatFs |
| :--- | :--- | :--- |
| Preparar o cartão | Empacotar e gravar com script, cartão inteiro dedicado ao jogo | Copiar arquivos; o cartão continua servindo para outros usos |
| Trocar ou acrescentar uma WAD | Regravar o `wads.bin` inteiro | Copiar ou apagar o arquivo, sem rebuild |
| Rebuild ao mudar as WADs | Sim (a tabela vai na imagem) | Não |
| Código na imagem | Referência | Cerca de 13 KB a mais (FatFs e a camada de disco) |
| Memória de dados (bss) | Referência | Cerca de 2 KB a menos (as cinco `struct` do FatFs somam 9,8 KB, e o índice cru de 4 KB e a cache de 8 setores saem) |
| Blocos por lump | $\lceil n/512 \rceil$ mais um | O mesmo, mais cerca de um bloco de FAT por arquivo aberto a cada 128 clusters (mapa de clusters) |
| Abrir uma WAD | Nenhum bloco | Cerca de 4 blocos para uma WAD de 12 MB com cluster de 32 KB |
| Leituras pequenas que alternam entre setores distantes | Cache de 8 setores | Um setor por arquivo aberto (pode reler mais) |

O FatFs é do ChaN e tem licença própria permissiva, de uso livre em projetos comerciais e abertos, que só pede manter o aviso de copyright no código-fonte (texto em `fatfs/LICENSE.txt` depois do `fetch.py`). Ele não fica neste repositório. A configuração do jogo é `port/ffconf.h`: somente leitura, FAT32 sem exFAT, nomes 8.3, uma unidade, sem relógio e com `FF_USE_FASTSEEK` (o mapa de clusters, que deixa o `f_lseek` independente do tamanho da WAD).

## 5. As teclas

### 5.1. Teclas do menu de escolha

| Tecla | O que faz |
| :--- | :--- |
| Seta para cima ou W | Item anterior |
| Seta para baixo ou S | Próximo item |
| Seta esquerda ou A | Nas listas do Master Levels e dos demos, vai para a coluna da esquerda |
| Seta direita ou D | Nas listas do Master Levels e dos demos, vai para a coluna da direita |
| Enter, E ou espaço | Escolhe o jogo; em "Master Levels", abre a lista; na lista, abre a fase; em "DEMOS", abre a lista de demos e roda a escolhida |
| Esc ou Backspace | Nas listas do Master Levels e dos demos, volta à escolha do jogo |

### 5.2. Teclas do jogo

São as mesmas nos três jogos e no Master Levels.

| Tecla | O que faz |
| :--- | :--- |
| W | Anda para a frente |
| S | Anda para trás |
| A | Desliza para a esquerda |
| D | Desliza para a direita |
| Seta esquerda | Gira para a esquerda |
| Seta direita | Gira para a direita |
| E | Usa e abre portas |
| Espaço ou Ctrl | Atira |
| Shift | Corre |
| Alt com as setas esquerda e direita | Desliza de lado |
| 1 a 7 | Troca de arma |
| Tab | Mostra o mapa |
| Esc | Abre o menu do jogo |
| F10 e depois Y | Quit Game: volta ao menu de escolha do jogo |

Nos menus do próprio jogo as quatro setas navegam, e W S A D e E fazem o papel de cima, baixo, esquerda, direita e Enter, exceto na digitação do nome de um jogo salvo, onde são letras. As teclas de cima e de baixo não têm função durante a partida.

## 6. Contribuição

Cada alteração entra por Pull Request para a `main`. As regras deste repositório estão no [CONTRIBUTING.md](CONTRIBUTING.md), que aponta para os guias da organização.

O CI de cada Pull Request roda os guias da organização para Python, C, shell e Markdown, executa o jogo no Spike, conferindo o CRC-32 do último quadro, e exige a subida de versão quando o pull request muda código (`Repository: Version-Bump`).

## 7. Licenças

O código deste repositório é Apache 2.0 (arquivo `LICENSE`). A `doomgeneric` e o código do DOOM são GPL-2.0 e não ficam neste repositório. O `fetch.py` os baixa na compilação.

O binário resultante junta o jogo e a camada de plataforma e por isso é GPL-2.0. Quem o distribuir deve incluir o texto da GPL-2.0 e a oferta do código-fonte correspondente. Alterações na `doomgeneric`, se forem necessárias, entram como arquivos `.patch` sob GPL-2.0.

O `doom1.wad` shareware tem licença própria, que permite redistribuir apenas o pacote original sem modificação. Ele também não fica neste repositório.

---

Copyright 2026 Insper. Licenciado sob a [Apache License, Version 2.0](LICENSE).
