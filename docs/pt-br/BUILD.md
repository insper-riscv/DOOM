# Build e execução no Spike

🌐 [Português](BUILD.md) · [English](../en/BUILD.md)

Porta da `doomgeneric` (GPL-2.0) para `-march=rv32im -mabi=ilp32`, sem A, sem C e sem unidade de ponto flutuante, executada no Spike com a WAD shareware v1.9 embutida.

## 1. Como obter as fontes e a WAD

```bash
uv run fetch.py
```

O script executa estes passos no host, que precisa de `git`, `curl`, `unzip` e `docker`.

1. Clona `github.com/ozkl/doomgeneric` em `doomgeneric/` no commit `e257a09527062bfb986b6e5e0780839b6cbd5b71` e aplica, em ordem, `patches/doomgeneric-speed.patch`, `patches/doomgeneric-speed2.patch` e todos os `patches/doomgeneric-speed3-*.patch`, em ordem alfabética.
2. Baixa o FatFs R0.15a para `fatfs/`, com o SHA-256 conferido.
3. Baixa o runtime da plataforma `doom` do Insper-RISC-V, no commit fixado, para `Insper-RISC-V/`.
4. Sem `--wad-dir`, baixa a `doom1.wad` shareware de `github.com/Doom-Utils/shareware-collection` (pasta `Doom 1.9`) para `doom1.wad` e confere o SHA-256 e o SHA-1 dela, que seguem na tabela.

| Item | Valor |
| :--- | :--- |
| Tamanho | 4196020 bytes |
| SHA-256 | `1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771` |
| SHA-1 | `5b2e249b9c5133ec987b3ea77596381dc0d6bc1d` |

A WAD e a doomgeneric não são versionadas. A WAD v1.8 do `libsdl.org` não serve, porque a `demo1` é da versão 1.9.

## 2. Como compilar

```bash
uv run build.py
```

O script executa no container `ghcr.io/insper-riscv/dev_tools:latest` e gera `build/doom.elf`.

| Variável | Padrão | Significado |
| :--- | :--- | :--- |
| `MODE` | `single` | `single` (uma WAD, sem menu nem cartão) ou `sd` (menu e WADs no cartão, para a placa); ver a seção 2.1 |
| `OPT` | `-O2` | Nível de otimização |
| `TARGET` | `spike` | `spike`, `layout` ou `board` (ver [PLACA.md](PLACA.md)) |
| `PLATFORM_DIR` | `Insper-RISC-V/src/cyclone-v/doom` | Pasta da plataforma `doom`, só no alvo `board` |
| `OUT` | `build` (`build-$TARGET` nos outros alvos) | Pasta de saída |
| `HUD` | o valor de `INTERACTIVE` | `1` desenha o contador de fps no canto da tela, só com `VIDEO=1`; sem a variável, o contador só aparece com `INTERACTIVE=1` e nunca com `MEASURE=1`. `HUD=1` com `MEASURE=1` mostra o contador também nas demos do menu (`MODE=sd`), mas o contador entra no quadro e muda o CRC-32 do último quadro; `force` equivale a `1`. `HUD=0` desliga. O contador grava o que mostra num histórico na SDRAM (`docs/pt-br/DEMOS-JTAG.md`, seção 4) |
| `WAD_SET` | `doom doom2 plutonia master` | Jogos do menu, com `MENU=1`; o `bench.py` usa outro padrão (ver [BENCHMARK.md](BENCHMARK.md)) |
| `MENU_AUTO` | 0 | `1`, com `MENU=1`, escolhe o jogo `MENU_AUTO_GAME` sem teclado e roda o `-timedemo` de `MENU_AUTO_DEMO` |
| `MENU_AUTO_GAME` | 0 | Posição do jogo no menu (0 é o primeiro) |
| `MENU_AUTO_DEMO` | `demo1` | Demo do `-timedemo`, `demo1` a `demo3` |
| `RAM_ORIGIN` | `0x40000000` | Origem da memória de dados |
| `RAM_LENGTH` | `0x04000000` | Comprimento da memória de dados (64 MiB) |
| `DEV_TOOLS_IMAGE` | `ghcr.io/insper-riscv/dev_tools:latest` | Imagem do container |

Para rodar já dentro de um container `dev_tools` com a pasta do projeto em `/w`, defina `DOOM_IN_CONTAINER=1`.

### 2.1. Os dois modos

A variável `MODE` escolhe como o jogo é montado. Ela só define padrões, e qualquer outra variável escrita vale sobre eles. O menu é a tela de escolha do jogo, e a WAD é o arquivo de dados dele.

| Modo | Para quê | O que liga |
| :--- | :--- | :--- |
| `single` (padrão) | Uma só WAD, a `doom1.wad` shareware, para rodar as demos, medir, depurar e otimizar | Só o alvo (`TARGET`); com `MODE=single` escrito, `MENU`, `SD`, `SDFS`, `ONDEMAND`, `MENU_AUTO` e `MENU_SCRIPT` dão erro |
| `sd` | Todas as WADs no cartão microSD, com o menu, na placa | `TARGET=board`, `MENU=1`, `VIDEO=1`, `INTERACTIVE=1`, `SD=demand` e `ONDEMAND=1`; `SDFS=fatfs` escolhe o cartão FAT32 |

```bash
uv run build.py && ./run.sh                    # single no Spike
TARGET=layout MEASURE=1 uv run build.py        # single com o tempo por quadro
MODE=sd MENU=1 SDFS=fatfs uv run scripts/image.py   # sd, para a placa
```

O modo `single` no Spike roda sem placa. A medição do tempo por quadro (`MEASURE=1`) existe nos alvos `layout` e `board`.

## 3. Como rodar no Spike

```bash
./run.sh
```

A execução roda `doom -iwad doom1.wad -timedemo demo1`, grava a saída em `build/spike.out` e `build/spike.err` e termina com erro se o CRC-32 do último quadro diferir do gabarito.

| Variável | Padrão | Significado |
| :--- | :--- | :--- |
| `TARGET` | `spike` | `spike` ou `layout`; o `board` não roda no Spike |
| `OUT` | `build` (`build-$TARGET` no `layout`) | Pasta do `doom.elf` e da saída |
| `EXPECTED_CRC32` | `67371a4f` | CRC-32 do último quadro que a execução tem de imprimir; um build com `VIDEO=1` pede `7b28220e` |

## 4. Resultado de referência

| Medida | Valor |
| :--- | :--- |
| Término | O `-timedemo` imprime `timed 5026 gametics in 4833 realtics` e encerra |
| Quadros entregues a `DG_DrawFrame` | 5065 |
| Instruções retiradas | 13817333080 |
| Instruções por quadro (média entre o primeiro e o último) | 2725483 |
| CRC-32 do último quadro (320x200 XRGB de 32 bits, bytes em ordem de memória) | `67371a4f` |
| Reprodutibilidade | Duas execuções geram saída idêntica |

O relógio virtual conta 100000 instruções por milissegundo (100 MHz com 1 instrução por ciclo), por isso o `fps` impresso pelo jogo (36,4) vale só para esse modelo.

## 5. Formato do binário e endereços

| Item | Valor |
| :--- | :--- |
| Formato | ELF32 RISC-V, carregado pelo Spike |
| Memória de instruções (código, constantes, valores iniciais de `.data` e, no `spike`, a WAD) | a partir de `0x1000`, comprimento `INSTR_LENGTH` |
| Memória de dados (dados, bss, heap e pilha) | origem `RAM_ORIGIN`, comprimento `RAM_LENGTH` (`0x40000000` e 64 MiB) |
| `.text` / `.rodata` / `.wad` / `.data` / `.bss` | 243176 / 102472 / 4196020 / 59796 / 244056 bytes |
| Pilha | 64 KiB no topo da memória de dados |
| Origem e comprimento | símbolos `RAM_ORIGIN` e `RAM_LENGTH` em `port/link.ld`, definidos só ali |

## 6. Estrutura da porta

| Arquivo | Função |
| :--- | :--- |
| `port/doom_platform.c` | As funções `DG_*`, o relógio virtual, a contagem de quadros e o CRC-32 (ponto único de conversão do framebuffer) |
| `port/doom_wad_mem.c` | Backend de WAD em memória, com `memcpy`, sem `open`, `read` nem `lseek` |
| `port/doom_runtime.c` | Saída no console do Spike (HTIF) ou na JTAG UART (`DOOM_CONSOLE_UART`), stubs de sistema de arquivos, `_exit` com o resumo e o bloco de resultado, e o `main` |
| `port/link.ld` | Linker script das memórias de instruções e de dados, com a WAD e o heap em endereços fixos nos alvos `layout` e `board` |
| `scripts/layout.sh` | Fonte única do mapa da SDRAM da placa |
| `scripts/image.py` | Monta a imagem da placa e imprime os comandos de uso |
| `scripts/load_flash.py` | Grava o jogo na memória de instruções da placa |
| `scripts/check_result.py` | Confere o resultado lido da placa |
| `scripts/benchmark/` e `scripts/cache_estudo/` | Medição de desempenho e estudo de caches |
| `scripts/vp_test/` e `scripts/sim/` | Teste de vídeo e teclado, e simulação GHDL |

---

Copyright 2026 Insper. Licenciado sob a [Apache License, Version 2.0](../../LICENSE).
