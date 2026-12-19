# DOOM na placa

🌐 [Português](PLACA.md) · [English](../en/BOARD.md)

O alvo `board` executa o mesmo `-timedemo demo1` do Spike na plataforma `doom` do [Insper-RISC-V](https://github.com/insper-riscv/Insper-RISC-V), na DE0-CV, sem tela. O jogo roda da SDRAM, o console sai pela JTAG UART e o último quadro é lido de volta com `dump-data` e comparado com o CRC-32 `67371a4f` do Spike.

## 1. Alvos do build

| Alvo | Console | Relógio | WAD | Uso |
| :--- | :--- | :--- | :--- | :--- |
| `spike` (padrão) | HTIF | Virtual, por `instret` | Embutida no ELF | Gabarito do `-timedemo` |
| `layout` | HTIF | Virtual, por `instret` | No ELF, em `WAD_ADDR` | Valida no Spike o código e o mapa de memória da placa |
| `board` | JTAG UART | `doom_clock.c` da plataforma | Fora do binário, por `load-data` | O binário da placa |

Os alvos `layout` e `board` compilam o mesmo código da porta, com as mesmas definições de endereços, e diferem só no console, no relógio e em onde a WAD entra. O `board` copia, pelo build, o `doom_clock.c` da plataforma (`Insper-RISC-V/src/cyclone-v/doom/runtime/`, baixado pelo `fetch.py` em commit fixado) e usa o `memory_map.h` dela para o endereço da UART. O repositório também guarda em `platform_doom/` uma cópia do runtime dessa plataforma, com o mapa da seção 2, que `PLATFORM_DIR=platform_doom` usa. Outra cópia da plataforma serve com `PLATFORM_DIR`, desde que esteja dentro da pasta do projeto, que o container monta.

## 2. Mapa da SDRAM

Todos os endereços vêm de `scripts/layout.sh`, que o `build.py`, o `run.sh` e o `image.py` leem. A SDRAM do chip tem 64 MiB e começa em `0x40000000`; a memória de dados do jogo ocupa os 60 MiB de baixo, até `0x43C00000`, e os 4 MiB do topo são a memória de instruções.

| Região | Endereço | Tamanho | Conteúdo |
| :--- | :--- | ---: | :--- |
| Código | `0x1000` (memória de instruções) | 548.808 B no `image.py` padrão, em até 4 MiB menos 4 KiB | O `doom.bin`, com código, constantes e valores iniciais de `.data` |
| Dados | `0x40000000` | Cerca de 300 KB no mesmo build, em até 1 MiB | `.data` e bss |
| WAD | `0x40100000` | 4.196.020 B | `doom1.wad`, carregada por `load-data` (seção 6) |
| Framebuffer | `0x40580000` | 256.000 B | 320x200 XRGB de 32 bits, fixo para o `dump-data` |
| Heap | `0x405C0000` | até a pilha | A zona do jogo e o `malloc` |
| Pilha | `0x43BEF000` a `0x43BFF000` | 64 KiB | Topo livre da memória de dados |
| Resultado | `0x43BFF000` | 64 B | Bloco de resultado (seção 4) |
| Palavras da plataforma | `0x43BFFBE0` a `0x43BFFFFF` | | `stdout`, `tohost`, `fromhost` e `launch`, do `platform.yaml` |

A WAD fica em `0x40100000` porque os dados com o bss acabam antes de `0x40100000` (o linker confere) e porque o endereço coincide com o exemplo da documentação da plataforma. O framebuffer e o heap ficam acima do fim da WAD (`0x404001B4`), com folga para a versão 4,5 MiB de uma WAD maior. A última página da memória de dados (`0x43BFF000`) é a que a cache de dados ignora, então o bloco de resultado e a campainha sempre refletem a memória real.

O jogo não usa o buffer `stdout` da plataforma (1 KiB linear, que truncaria a saída longa do jogo). O console é a UART.

## 3. Console e relógio

A UART é a JTAG UART da plataforma (janela `0xC0000000`, `RV32_UART_BASE`), com o protocolo de `runtime/stdio.c` da plataforma. O estado fica em `+8`, e o programa só envia depois que um hospedeiro varreu a UART (bit 17), esperando lugar na fila por no máximo 200.000 leituras. Por isso o console precisa estar aberto (`riscv-tools console`) para o texto aparecer, e o resultado em si não depende dele. O jogo imprime o progresso a cada 100 quadros e, no fim, repete o resumo a cada 2 s.

`DG_GetTicksMs` é a do `doom_clock.c` da plataforma, a partir do CSR `time`, com 1.000 ticks por milissegundo. O jogo não depende dela para o resultado do `-timedemo`, que roda sem relógio de parede.

## 4. Bloco de resultado

No fim do `-timedemo` o jogo grava 11 palavras de 32 bits a partir de `0x43BFF000` e a magia por último. Ele zera a magia ao iniciar, então um resultado velho nunca vale.

| Palavra | Campo | Significado |
| ---: | :--- | :--- |
| 0 | `magic` | `0x53455244` (bytes `DRES`) quando o bloco está completo |
| 1 | `exit` | Código de saída do jogo (`-1` no fim do `-timedemo`) |
| 2 | `crc32` | CRC-32 (IEEE) do framebuffer, o gabarito `67371a4f`; é ele, e não `frames`, que se compara com o Spike |
| 3 | `frames` | Quadros entregues (5065 no Spike; na placa a tela de abertura depende do relógio e o valor pode diferir) |
| 4 e 5 | `instret` | Instruções retiradas, parte baixa e alta |
| 6 | `per_frame` | Instruções por quadro (2.725.483 no Spike) |
| 7 | `fb_addr` | Endereço do framebuffer |
| 8 | `ms` | Milissegundos do `DG_GetTicksMs` ao terminar |
| 9 e 10 | `cycle` | Ciclos, parte baixa e alta (com o `instret`, dá o CPI) |

## 5. Preparar a placa

O passo a passo completo, do `.sof` ao menu no monitor, está em [INSTALAR.md](INSTALAR.md). A plataforma `doom` tem a memória de instruções como janela da SDRAM e não tem carregador: a BOOT salta direto para `0x1000`, onde o `scripts/load_flash.py` grava o `doom.bin`. A descrição da plataforma está em [`docs/pt-br/platform/doom.md`](https://github.com/insper-riscv/Insper-RISC-V/blob/main/docs/pt-br/platform/doom.md) do Insper-RISC-V.

## 6. Comandos

`scripts/image.py` compila o alvo `board`, confere que o binário cabe na memória de instruções e o tamanho da WAD, e imprime comandos com os valores deste mapa. A execução completa segue esta ordem, com o `.sof` e a gravação de [INSTALAR.md](INSTALAR.md).

| Passo | Ação |
| ---: | :--- |
| 1 | Compilar o `doom.bin` com `uv run fetch.py` e `uv run scripts/image.py` |
| 2 | Programar o `.sof` (INSTALAR.md, seção 6, passo 3) |
| 3 | Carregar a WAD com o `load-data` abaixo |
| 4 | Gravar o `build-board/doom.bin` com o `scripts/load_flash.py` (INSTALAR.md, seção 6, passo 4) |
| 5 | Programar o `.sof` de novo, o que reinicia o núcleo e começa o `-timedemo` |
| 6 | Ler o console, o bloco de resultado e o framebuffer com os comandos abaixo |

Os comandos usam `INSPER_RISCV` apontando para um clone do Insper-RISC-V.

```bash
RT="riscv-tools --root $INSPER_RISCV --config src/cyclone-v/doom/config.yaml"

# passo 3
$RT load-data doom1.wad --address 0x40100000 --no-launch

# passo 6
$RT console
$RT dump-data build-board/result.mif --start-word 15727616 --words 16
$RT dump-data build-board/fb.mif --start-word 1441792 --words 64000
uv run --no-project scripts/check_result.py build-board/result.mif --frame build-board/fb.mif --png build-board/frame.png
```

O `load-data` escreve a WAD pela porta de depuração da SDRAM e a lê de volta. A opção `--no-launch` é necessária porque a plataforma não reserva a palavra `launch`. O `console` e o `dump-data` usam o mesmo cabo JTAG e não rodam ao mesmo tempo: deixe o console até aparecer a linha `DOOM-D0: exit=-1 frames=... frame_crc32=...`, encerre com Ctrl-C e leia os dumps. O `check_result.py` confere a magia e o `crc32` do bloco com o do Spike e, com o framebuffer, recalcula o CRC-32 dos bytes lidos e grava o PNG do último quadro.

O `--start-word` do `dump-data` é a distância à base da SDRAM em palavras, `(endereço - 0x40000000) / 4`, em decimal: 15727616 para o resultado e 1441792 para o framebuffer, de 64.000 palavras. A leitura do framebuffer pelo JTAG leva alguns minutos.

## 7. Conferência sem a placa

| Conferência | Resultado |
| :--- | :--- |
| Alvo `spike` | CRC-32 `67371a4f`, 5065 quadros |
| Alvo `layout` no Spike | Mesmo código e mapa da placa (WAD em `0x40100000`, framebuffer em `0x40580000`, heap em `0x405C0000`, pilha até `0x43BFF000`): CRC-32 `67371a4f`, 5065 quadros |
| Alvo `board` | Compila com `-Wall -Wextra -Werror` no `dev_tools` (GCC 16.1, picolibc), 548.808 bytes, sem `div` no relógio |

## 8. Simulação GHDL

Os scripts de `scripts/sim/` requerem uma plataforma `doom` com o carregador da memória de instruções (banca A) e a campainha `launch`. A plataforma da `main` do Insper-RISC-V não tem nenhum dos dois, e o gerador de imagens dela não fornece o que o `gen_sim_images.py` importa. Os testes de simulação da plataforma estão no repositório Insper-RISC-V.

## 9. Medição de CPI por janelas de quadros

Com `MEASURE=1` no build (alvos `layout` e `board`), `DG_DrawFrame` grava, a cada 100 quadros entregues, um instantâneo de `cycle`, `instret` e, na placa, dos nove contadores de evento do Zihpm (índices 3 a 11: parada de mul/div, espera pela memória de dados externa, desvio tomado, acesso desalinhado, falha da cache de instruções, falha da cache de dados, espera pela memória de instruções, parada por load-use e operação fundida) no bloco de `scripts/layout.sh` (`MEASURE_ADDR`, 0x43000000, 64 B de cabeçalho e 64 instantâneos de 64 B). Com o menu (`MENU=1`), o `scripts/wads.py` calcula o mapa das WADs e o `wads.env` que ele grava passa a valer no build, com o bloco em 0x43780000, logo acima do fim da área das WADs, do framebuffer e do heap. `MEASURE_STOP=N` encerra o jogo ao entregar o quadro N. Sem `MEASURE` o build não contém o código de medição.

```bash
MEASURE=1 MEASURE_STOP=400 uv run scripts/image.py
# depois da gravacao (secao 6) e da execucao:
riscv-tools --root "$INSPER_RISCV" --config src/cyclone-v/doom/config.yaml dump-data build-board/meas.mif --start-word 12582912 --words 1040
uv run --no-project scripts/measure_report.py build-board/meas.mif
```

O `--start-word` de 12582912 é o de `0x43000000`, o build sem menu. Com `MENU=1` o bloco está em `0x43780000`, e o `--start-word` é 14548992.

No Spike (`TARGET=layout MEASURE=1`) o CRC-32 do último quadro continua `67371a4f` e as instruções por quadro são 2.725.513 (2.725.483 sem `MEASURE`).

## 10. Vídeo indexado e teclado PS/2

Com `VIDEO=1` no build (alvos `layout` e `board`), a doomgeneric é compilada com `CMAP256`: o jogo entrega 320x200 bytes de índice de paleta, o formato nativo do DOOM, em vez do XRGB de 32 bits. O alvo `board` liga então o periférico `VIDEO` (janela em `0x80100000`) e o `KBD` (`0x80007000`) da plataforma `doom`, e o alvo `layout` só calcula o CRC-32 dos quadros, para o Spike servir de gabarito.

| Variável | Padrão | Significado |
| :--- | :--- | :--- |
| `VIDEO` | 0 | 1 liga o framebuffer indexado e, no alvo `board`, o VIDEO e o KBD |
| `INTERACTIVE` | 0 | 1 executa `doom -iwad doom1.wad` (título, menu, jogo e demo de atração) em vez do `-timedemo demo1` |
| `VSYNC` | 1 | 0 tira a espera pelo início do apagamento vertical antes de escrever o quadro (com `MEASURE=1` o padrão é 0) |
| `VCRC_FRAMES` | 32 | Quantos quadros iniciais guardam o CRC-32 dos índices e da paleta (com `MEASURE=1` o padrão é 0) |
| `FB_SCRATCH` | 0 | 1 põe o quadro indexado na janela scratch da cache de dados (seção 10.6) |
| `PROFILE` | 0 | 1 acrescenta à linha de 5 s uma linha `[PERFIL]` com os kciclos e as kinstruções por quadro de cada região do `DG_DrawFrame` (cópia, preparo, vsync, escrita e o resto) |

### 10.1. Vídeo

| Item | Valor |
| :--- | :--- |
| Quadro | `DG_DrawFrame` copia as 16.000 palavras de `DG_ScreenBuffer` para `0x80120000` com stores de palavra, quatro pixels cada, sem leitura antes da escrita |
| Paleta | 256 palavras em `0x80100400`, escritas quando o DOOM chama `I_SetPalette` (`palette_changed`) e a cada tela do menu. O formato depende da placa (seção 10.1.1) |
| Sincronismo | O quadro só é escrito depois que o contador de quadros do VIDEO (`+8`) muda, isto é, no início do apagamento vertical; a escrita anda mais rápido que a varredura e não rasga a imagem |
| Ligar | O registrador de controle (`+0`) recebe 1 depois do primeiro quadro |

#### 10.1.1. Largura do canal de cor

Os bits 23:16 do registrador de formato do VIDEO (`+16`) dizem quantos bits cada canal de cor tem na placa, e o jogo monta a palavra da paleta com essa largura. A mesma imagem `doom.bin` serve nas duas placas.

| Placa | Bits por canal | Palavra da paleta | Valor de cada canal |
| :--- | ---: | :--- | :--- |
| DE0-CV | 4 | RGB444, vermelho nos bits 11:8 | Os 4 bits altos do canal de 8 bits |
| DE2-115 | 8 | RGB888, vermelho nos bits 23:16 | Os 8 bits do canal |

Um campo zerado ou acima de 10 vale 4 bits. O bloco de estatísticas, o `MENUDUMP` do Spike e a escolha das cores do HUD e do logo usam sempre a forma RGB444, então os valores de CRC-32 são os mesmos nas duas placas. A conta da palavra tem teste no computador.

```bash
gcc -std=gnu17 -Wall -Wextra -Werror -Iport scripts/test_palette.c -o test_palette && ./test_palette
```

### 10.2. Teclado

O decodificador do conjunto 2 (`port/doom_kbd.c`) trata o prefixo `E0`, o `F0` de soltura, a repetição automática (uma tecla já pressionada não gera novo evento) e descarta `00`, `FA`, `AA`, `FE` e `FF`. Os eventos entram numa fila de 64 posições e `DG_GetKey` lê o KBD por sondagem a cada chamada. Um estouro da fila de 16 bytes do KBD solta todas as teclas.

| Tecla | Ação no jogo |
| :--- | :--- |
| W e S | Andar para a frente e para trás |
| A e D | Deslizar para a esquerda e para a direita |
| Setas esquerda e direita | Girar a câmera |
| Setas cima e baixo | Sem função no jogo |
| E | Usar, abrir portas e interruptores |
| Espaço, Ctrl esquerdo ou direito | Atirar |
| Shift | Correr |
| Alt (com as setas esquerda e direita) | Deslizar de lado |
| Nos menus: W, S, A, D e E | Cima, baixo, esquerda (diminui o controle deslizante), direita (aumenta) e confirmar (como o Enter) |
| Nos menus: as quatro setas, Enter, Esc | Navegar e escolher |
| Nos menus: Y, N e as demais letras | Confirmações e atalhos do DOOM (N, O, L, Q...) sem mudança |
| Digitando o nome de um save | Todas as letras, WASD e E inclusive |
| Tab, Backspace, F1 a F12 | Mapa, apagar, as teclas do DOOM |
| Letras, dígitos, `-`, `=`, vírgula e ponto | ASCII, como os menus (`y` e `n`), os nomes de save e os cheats esperam |

As letras do movimento e do uso, e o espaço do tiro, são o ASCII que o decodificador entrega. O jogo as lê como `key_up`, `key_down`, `key_strafeleft`, `key_straferight`, `key_use` e `key_fire`, trocados em `I_InitInput` (`__wrap_I_InitInput`, depois do `M_LoadDefaults`). Por isso as letras seguem valendo na digitação de texto. O decodificador detecta o menu ativo com `menuactive` (doomstat.h) e a digitação do nome de um save com `saveStringEnter` (m_menu.c): com o menu ativo e sem digitação, W, S, A, D e E viram `KEY_UPARROW`, `KEY_DOWNARROW`, `KEY_LEFTARROW`, `KEY_RIGHTARROW` e `KEY_ENTER` no momento em que a tecla é pressionada, e a soltura entrega a mesma tecla do pressionamento, então abrir ou fechar o menu com a tecla pressionada não deixa nada preso.

O teste do decodificador roda no computador: `gcc -std=gnu17 -Wall -Wextra -Werror -DDOOM_KBD_HOST_TEST -Idoomgeneric/doomgeneric -Iport scripts/test_kbd.c port/doom_kbd.c -o test_kbd && ./test_kbd`.

### 10.3. Acompanhamento pela JTAG UART

A cada 5 s o jogo imprime uma linha com os quadros por segundo da janela, o total de quadros, quantas vezes a paleta foi escrita, as teclas pressionadas e soltas e o registro dos eventos recebidos (`+75e` é a seta para cima pressionada, `-75e` solta, `e` marca o prefixo estendido), e uma segunda com o CRC-32 dos índices dos quadros 1, 2, 4, 8, 16 e 32 e o da paleta.

O mesmo conteúdo fica na SDRAM, no bloco de estatísticas de `scripts/layout.sh` (`VSTAT_ADDR`, `0x43BFF100`, palavra 15727680 do `dump-data`, com o cabeçalho e os pares de CRC descritos em `port/doom_video.h`), para quem lê sem console aberto.

### 10.4. Gabarito do Spike

No Spike (`TARGET=layout VIDEO=1`), o CRC-32 do último quadro do `-timedemo demo1` com os 64.000 índices é `7b28220e`, com 5065 quadros e 873.609 instruções por quadro (contra 2.725.483 do XRGB). Com `INTERACTIVE=1` os 32 primeiros quadros são a tela de título, de CRC-32 `b6290c41` e paleta `bc869b57`, e a placa deve imprimir os mesmos valores.

### 10.5. Reinício do jogo

Com `INTERACTIVE=1` o programa tem um reinício limpo: restaura o `.data` a partir da cópia tirada no início do `main` (`DOOM_DATA_BACKUP_ADDR`, `0x43800000`) e salta para o `_start`, que zera o bss e chama o `main` de novo. A WAD e o binário já estão na SDRAM e nada é recarregado. Três caminhos levam a ele.

| Causa | Mensagem na UART |
| :--- | :--- |
| Quit Game do menu (o `I_Quit` é envolvido por `--wrap`, porque o original volta ao jogo sobre o vídeo já liberado) | `[DOOM] Quit Game: reiniciando o jogo (titulo e menu)` |
| Fim do programa por erro (`I_Error`, `exit`), depois de 3 s | `[DOOM] fim do programa (codigo N): reiniciando em 3 s` |
| Inatividade | `[DOOM] Inatividade de 15 min: reiniciando o jogo` |

A inatividade conta pelo relógio do jogo (`DG_GetTicksMs`) o tempo sem nenhum byte do teclado (tecla pressionada, solta ou repetida). Passado `DOOM_IDLE_RESET_MS` (15 min, ou `IDLE_MS=N` em ms no `build.py`), o jogo reinicia se estiver numa partida, no menu aberto, num intervalo entre fases ou no final. No título e no demo de atração, com o menu fechado, não faz nada. A contagem começa no primeiro quadro de cada boot, então não dispara durante o boot.

No Spike, `IDLE_MS=20000 TESTKEYS=3 VIDEO=1 INTERACTIVE=1 TARGET=layout` abre o menu no quadro 300 e aperta uma tecla no quadro 900: o jogo reinicia 20 s depois da última tecla (a 16,6 s de relógio, reinicia a 36,6 s) e não 20 s depois da abertura do menu.

### 10.6. Quadro na memória scratch da cache de dados

Com `FB_SCRATCH=1` (padrão 0), o quadro indexado de 320x200 (`DG_ScreenBuffer`, 64.000 B) deixa a SDRAM e passa a ficar na janela `scratch` da cache de dados, em `FB_SCRATCH_ADDR` (`0x43BD0000`, em `scripts/layout.sh`). As cerca de 100 mil escritas de 1 B por pixel de `R_DrawColumn` e `R_DrawSpan` ficam dentro da cache e não vão à SDRAM. O build só muda o endereço que já entra por `-DDOOM_FB_ADDR`; nenhum arquivo de `port/` muda, e sem `FB_SCRATCH` o build não muda.

| Item | Valor |
| :--- | :--- |
| Alvos | `layout` e `board`, com `VIDEO=1` (o quadro XRGB de 256.000 B não cabe) |
| Janela | `0x43BD0000` a `0x43BDFFFF`, 64 KiB, dos quais o quadro usa 64.000 B |
| `platform.yaml` | `scratch_kib: 64` e `scratch_base: 0x43BD0000` |
| Regras da plataforma | A base é múltipla do tamanho (regra do `dcache.vhd`) e a janela não cobre o bloco de resultado (`0x43BFF000`); a pilha (`0x43BEF000` a `0x43BFF000`) fica fora dela |
| Efeito no `dump-data` | O quadro não está mais na SDRAM, então o `dump-data` do framebuffer não o lê; o CRC-32 dos quadros segue no bloco de resultado e na JTAG UART |

A plataforma `doom` precisa ser sintetizada com o scratch de 64 KiB; sem ele o endereço cai na SDRAM comum e o jogo roda, mas sem o ganho. O `platform.yaml` do Insper-RISC-V declara `scratch_kib: 32` em `0x43BE8000`, e a mudança para os valores da tabela é feita naquele repositório.

Medição na DE2-115, núcleo a 100 MHz, SDRAM a 133,333 MHz com CL2, DOOM II `demo3` até o quadro 2400, sem vsync, imagem com o amostrador de PC ligado nas duas (custo de cerca de 2,5% em ambas):

| | Quadro na SDRAM | `FB_SCRATCH=1` |
| :--- | ---: | ---: |
| Tempo do bloco de resultado | 73.331 ms | 69.218 ms (-5,6%) |
| CRC-32 dos quadros (bloco de resultado) | 3901344716 | 3901344716 |
| Elementos lógicos (LEs) | 26.479 | 26.018 |
| Bits de memória | 1,41 M | 1,67 M |
| Timing a 100 MHz | | Fecha nas sementes 1, 2, 3, 6 e 11 |

O perfil do amostrador de PC dá `R_DrawColumn` 36,8%, `R_StoreWallRange` 18,6% e `R_DrawSpan` 10,9% do tempo. A tabela é da DE2-115.

## 11. Menu de escolha do jogo e as suas WADs

Com `MENU=1` (que pede `VIDEO=1` e `INTERACTIVE=1`) a placa mostra, antes do DOOM, um menu no estilo do jogo para escolher entre as WADs que o usuário forneceu. O build usa as WADs de uma pasta indicada pelo usuário, no lugar da `doom1.wad` shareware.

### 11.1. Indicar as WADs

```bash
uv run fetch.py --wad-dir /caminho/das/wads
```

O `fetch.py` guarda a pasta em `.wad-dir`, não baixa a `doom1.wad` e lista o que achou. A busca vai até quatro níveis abaixo, sem diferenciar maiúsculas de minúsculas, e procura `doom.wad`, `doom2.wad`, `plutonia.wad`, `tnt.wad` e as WADs do Master Levels (as de uma pasta `master`, com o `DOOM2.MAP` que diz o mapa de cada uma). Sem `--wad-dir`, o `fetch.py` baixa a shareware. A variável `WAD_DIR` tem o mesmo efeito para um build avulso.

| Variável | Padrão | Significado |
| :--- | :--- | :--- |
| `WAD_DIR` | a pasta de `.wad-dir` | Pasta das WADs |
| `WAD_SET` | `doom doom2 plutonia master` | Jogos do menu, em ordem: `doom`, `doom2`, `plutonia`, `tnt` e `master` |
| `MENU` | 0 | 1 liga o menu |

O Master Levels usa o `doom2.wad` como base, então `master` exige `doom2` no `WAD_SET`. Só os jogos do `WAD_SET` aparecem no menu.

| Nome | Jogo | WAD procurada na pasta |
| :--- | :--- | :--- |
| `doom` | The Ultimate DOOM, 4 episódios | `doom.wad` |
| `doom2` | DOOM II | `doom2.wad` |
| `plutonia` | The Plutonia Experiment | `plutonia.wad` |
| `tnt` | TNT: Evilution | `tnt.wad` |
| `master` | Master Levels, 20 fases sobre o DOOM II | As WADs da pasta `master`, com o `DOOM2.MAP` |

### 11.2. Quanto cabe na SDRAM

As WADs ficam em sequência a partir de `0x40100000`, cada uma alinhada a 4 KiB, num arquivo único `build-board/wads.bin`. Depois delas vêm o framebuffer e um heap de 7 MB, que têm de acabar antes de `0x43780000`. O `scripts/wads.py` calcula o mapa e recusa um conjunto que não cabe, dizendo o que tirar.

| Conjunto | Tamanho das WADs | Cabe |
| :--- | ---: | :--- |
| `doom doom2 plutonia master` | 48,2 MB | Sim |
| `doom doom2 tnt master` | 49,0 MB | Sim |
| `doom plutonia tnt` | 48,0 MB | Sim |
| `doom doom2 plutonia tnt` | 62,6 MB | Não |

Sobram cerca de 49,5 MB para as WADs. Para montar outro conjunto, some os tamanhos originais da versão 1.9 e fique abaixo desse total.

| WAD | Tamanho |
| :--- | ---: |
| `doom.wad` (Ultimate DOOM) | 12,4 MB |
| `doom2.wad` | 14,6 MB |
| `plutonia.wad` | 17,4 MB |
| `tnt.wad` | 18,2 MB |
| Master Levels (as 20 fases juntas) | 3,8 MB |

### 11.3. Carregar e usar

```bash
MENU=1 VIDEO=1 INTERACTIVE=1 uv run scripts/image.py
```

A imagem da placa sai com `-O3 -funroll-loops -flto` por padrão (a variável `OPT` escolhe outro nível). No timedemo do Spike com `VIDEO=1` isso reduz as instruções por quadro de 873.609 (`-O2`) para 839.983 (3,8 %), com o mesmo CRC-32 dos quadros. Entre os comandos que o `image.py` imprime está o `load-data build-board/wads.bin --address 0x40100000 --no-launch`: a carga das WADs é uma só, e o jogo acha cada uma pelo nome numa tabela que o build embute.

O menu usa a arte da primeira WAD (fundo, caveira e fonte). Setas ou W e S movem, Enter, E ou espaço escolhem, e Esc volta. A escolha de um jogo abre o DOOM com `-iwad` dele. A escolha de uma fase do Master Levels abre o DOOM II com a WAD da fase e `-warp` no mapa certo, como o programa de carga do pacote faz. Ao sair do jogo (Quit Game, fim por erro ou inatividade), o programa reinicia e volta ao menu de escolha do jogo. O End Game do menu do DOOM (Esc) não reinicia o programa: leva à tela de título do jogo atual.

### 11.4. Conferir o menu no Spike

```bash
./scripts/menu_test.sh
```

O script compila o alvo `layout` com um roteiro de teclas (`MENU_SCRIPT`: `u` e `d` sobem e descem, `l` e `r` mudam de coluna, `e` escolhe, `b` volta, `p` guarda a tela), roda no Spike, confere a escolha devolvida e grava as telas em `build-layout/menu-png/`. Com `MENU_STOP=0` o jogo segue depois da escolha e abre a WAD escolhida.

---

Copyright 2026 Insper. Licenciado sob a [Apache License, Version 2.0](../../LICENSE).
