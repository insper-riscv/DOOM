# Demos pelo menu e teclas pelo JTAG

🌐 [Português](DEMOS-JTAG.md) · [English](../en/DEMOS-JTAG.md)

Este guia descreve o submenu de demos do menu de escolha e a caixa de teclas que deixa o computador operar o menu pelo JTAG. Os dois valem para a imagem da placa com `MENU=1` (`MODE=sd`) e servem para medir várias demos com uma só gravação.

## 1. O submenu de demos

O último item da página dos jogos, `DEMOS`, abre uma lista com as demos de cada WAD que o menu achou. O DOOM traz 4 (`DEMO1` a `DEMO4`), o DOOM II, o Plutonia e o TNT trazem 3 cada, e o Master Levels não traz nenhuma. Escolher um item abre o jogo com `-timedemo demoN`, e a lump `DEMOn` vem da própria WAD, sem arquivo extra no cartão.

| Tecla | O que faz na lista |
| :--- | :--- |
| Setas para cima e para baixo, ou W e S | Item anterior ou próximo, dentro da coluna |
| Setas esquerda e direita, ou A e D | Troca de coluna (7 itens por coluna) |
| Enter, E ou espaço | Roda a demo |
| Esc ou Backspace | Volta à escolha do jogo |

Ao fim da demo o programa reinicia sozinho e volta ao menu. Com `MEASURE=1`, o jogo grava o resultado antes do reinício.

## 2. A caixa de teclas

A caixa fica na última página da memória de dados, a partir de `0x43BFF400` (`DOOM_MENU_KEYBOX_ADDR`, em `port/doom_menu.h`). O computador escreve nela pela porta de depuração da SDRAM e o menu consome o que achar, como se fosse o teclado. O endereço de palavra que o `sdram_dbg.tcl` usa é `(endereço - 0x40000000) / 4`, ou seja, `15727872` para a palavra 0.

| Palavra | Quem escreve | Conteúdo |
| ---: | :--- | :--- |
| 0 | Computador | Uma tecla: `u`, `d`, `l`, `r` (setas), `e` (Enter) ou `b` (Esc); o menu a zera ao consumir |
| 1 | Menu | Quantas teclas já consumiu |
| 2 | Menu | Estado: página × 256 + item escolhido |
| 3 | Computador | Comando para o jogo: `q` volta ao menu como o Quit Game, `x` entrega F10 e Y ao jogo |
| 6 | Programa | Escolha feita: `0xD0000000` + índice da IWAD × 256 + número da demo |
| 8 a 39 | Computador | Fila de até 32 teclas |
| 40 | Computador | Quantidade de teclas da fila |
| 41 | Computador | Número do lote da fila, gravado por último |

A SDRAM guarda o que a imagem anterior deixou, e por isso o menu zera as palavras 0, 1, 3, 40 e 41 ao iniciar.

### 2.1. A fila

A fila entrega uma sequência inteira numa só gravação JTAG. O computador grava as teclas nas palavras 8 a 39, depois a quantidade na palavra 40 e, por último, o número do lote na palavra 41, com um valor diferente do anterior. Um número de lote novo reinicia a leitura da fila, que o menu consome uma tecla por ciclo. Com o comando `load` do `sdram_dbg.tcl`, as 34 palavras (32 teclas, quantidade e lote) vão numa só sessão, a partir do endereço de palavra `15727880`.

Para rodar a Plutonia DEMO1, com o menu no início, a fila é `dddddere`: cinco descidas até `DEMOS`, `e` para abrir, `r` para a segunda coluna (a demo de índice 7) e `e` para rodar.

## 3. Medição pelo cartão

Com `SD=demand`, o bloco de resultado (`DOOM_RESULT_ADDR`) leva as estatísticas do cartão, e uma cópia dele fica em `0x43BFF600`.

| Palavra | Conteúdo |
| ---: | :--- |
| 11 | Blocos lidos do cartão |
| 12 | Leituras atendidas pela cache |
| 13 | Chamadas de leitura |
| 14 | Tempo total no cartão, em µs |
| 15 | Leitura mais demorada, em µs |
| 16 | Blocos relidos por erro |
| 17 a 21 | O cartão até o primeiro quadro (blocos, chamadas, tempo, maior leitura e o instante em ms) |

A diferença entre o fim da execução (palavras 11 a 15) e o instante do primeiro quadro (palavras 17 a 20) é o cartão durante o jogo. O reinício que volta ao menu zera a magia do bloco de resultado, e a cópia em `0x43BFF600` (24 palavras) guarda o resultado completo para o computador ler depois.

## 4. Histórico do contador de FPS

Com o contador de FPS ligado (`DOOM_FPS_HUD`, o padrão da imagem interativa com vídeo, ou `HUD=1`; ver `docs/pt-br/BUILD.md`), o jogo grava na SDRAM cada valor que o contador mostra, para o computador ler pelo JTAG e comparar com o que se vê na tela. O histórico começa em `0x43BE0000` (`DOOM_FPS_HIST_ADDR`, que a build pode sobrescrever) e ocupa 258 palavras, até `0x43BE0408`.

| Palavra | Conteúdo |
| ---: | :--- |
| 0 | Quantas amostras já foram gravadas; o jogo a zera na primeira gravação |
| 1 | O último valor mostrado |
| 2 a 257 | Anel de 256 amostras, a amostra de número `n` na palavra `2 + n % 256` |

Cada amostra é `(segundos desde o boot << 16) | fps mostrado`. O jogo grava uma por segundo, no instante em que o contador fecha a janela de 1 s e passa a mostrar o valor novo. Depois de 256 amostras o anel recomeça pela palavra 2, e a palavra 0 segue contando.

A região está livre no mapa da SDRAM (`scripts/layout.sh` e `docs/pt-br/PLACA.md`). Ela começa onde termina a janela scratch da cache (`0x43BE0000`) e acaba antes da pilha (`0x43BEF000` a `0x43BFF000`), do anel de log do console (`0x43BF0000`), do bloco de resultado (`0x43BFF000`) e da caixa de teclas (`0x43BFF400`). O endereço de palavra é `(0x43BE0000 - 0x40000000) / 4 = 15695872`.

```bash
riscv-tools dump-data fps.mif --start-word 15695872 --words 258   # pelo riscv-tools
read 15695872 258                                               # no sdram_dbg.tcl
```

Sem `DOOM_FPS_HUD` o código não é compilado e a região não é tocada.

## 5. Antes e depois

Medido na DE2-115, com o cartão FAT32 e a imagem `SDFS=fatfs`.

| Item | Antes | Depois |
| :--- | :--- | :--- |
| Escolher a demo | Imagem nova por demo | Fila de teclas, 3 s |
| Gravar a imagem por JTAG | A cada demo | 502 s, uma vez por mudança de código |
| Uma demo, do envio ao fim | Cerca de 20 a 30 min com a gravação | Cerca de 75 s, mais cerca de 20 s para o menu voltar |
| Demos em sequência sem regravar | Não | Plutonia DEMO1 e DOOM II DEMO3 |

O cartão pesa na carga da fase e quase nada durante o jogo.

| Demo | Até o primeiro quadro | Durante os 1999 quadros |
| :--- | :--- | :--- |
| Plutonia DEMO1 | 19.082 blocos, 7,49 s | 465 blocos em 48 chamadas, 0,14 s |
| DOOM II DEMO3 | 16.894 blocos, 6,59 s | 484 blocos em 37 chamadas, 0,14 s |

---

Copyright 2026 Insper. Licenciado sob a [Apache License, Version 2.0](../../LICENSE).
