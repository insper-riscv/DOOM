# Demos from the menu and keys over JTAG

🌐 [Português](../pt-br/DEMOS-JTAG.md) · [English](DEMOS-JTAG.md)

This guide describes the demo submenu of the choice menu and the key box that lets the computer drive the menu over JTAG. Both apply to the board image with `MENU=1` (`MODE=sd`) and let you measure several demos with a single flash.

## 1. The demo submenu

The last item of the games page, `DEMOS`, opens a list with the demos of each WAD the menu found. DOOM has 4 (`DEMO1` to `DEMO4`), DOOM II, Plutonia and TNT have 3 each, and Master Levels has none. Choosing an item opens the game with `-timedemo demoN`, and the `DEMOn` lump comes from the WAD itself, with no extra file on the card.

| Key | What it does in the list |
| :--- | :--- |
| Up and down arrows, or W and S | Previous or next item, inside the column |
| Left and right arrows, or A and D | Switches column (7 items per column) |
| Enter, E or space | Runs the demo |
| Esc or Backspace | Returns to the game choice |

When the demo ends the program restarts by itself and returns to the menu. With `MEASURE=1`, the game writes the result before the restart.

## 2. The key box

The box sits in the last page of the data memory, from `0x43BFF400` (`DOOM_MENU_KEYBOX_ADDR`, in `port/doom_menu.h`). The computer writes to it through the SDRAM debug port and the menu consumes what it finds, as if it came from the keyboard. The word address that `sdram_dbg.tcl` uses is `(address - 0x40000000) / 4`, that is, `15727872` for word 0.

| Word | Written by | Content |
| ---: | :--- | :--- |
| 0 | Computer | One key: `u`, `d`, `l`, `r` (arrows), `e` (Enter) or `b` (Esc); the menu clears it when it consumes it |
| 1 | Menu | How many keys it has consumed |
| 2 | Menu | State: page × 256 + chosen item |
| 3 | Computer | Command for the game: `q` returns to the menu like Quit Game, `x` delivers F10 and Y to the game |
| 6 | Program | The choice made: `0xD0000000` + IWAD index × 256 + demo number |
| 8 to 39 | Computer | Queue of up to 32 keys |
| 40 | Computer | Number of keys in the queue |
| 41 | Computer | Queue batch number, written last |

The SDRAM keeps what the previous image left, so the menu clears words 0, 1, 3, 40 and 41 at start.

### 2.1. The queue

The queue delivers a whole sequence in a single JTAG write. The computer writes the keys to words 8 to 39, then the count to word 40 and, last, the batch number to word 41, with a value different from the previous one. A new batch number restarts the queue reading, which the menu consumes one key per cycle. With the `load` command of `sdram_dbg.tcl`, the 34 words (32 keys, count and batch) go in one session, from the word address `15727880`.

To run Plutonia DEMO1, with the menu at the start, the queue is `dddddere`: five downs to `DEMOS`, `e` to open, `r` for the second column (the demo at index 7) and `e` to run.

## 3. Measuring through the card

With `SD=demand`, the result block (`DOOM_RESULT_ADDR`) carries the card statistics, and a copy of it stays at `0x43BFF600`.

| Word | Content |
| ---: | :--- |
| 11 | Blocks read from the card |
| 12 | Reads served by the cache |
| 13 | Read calls |
| 14 | Total time in the card, in µs |
| 15 | Slowest read, in µs |
| 16 | Blocks re-read after an error |
| 17 to 21 | The card up to the first frame (blocks, calls, time, slowest read and the instant in ms) |

The difference between the end of the run (words 11 to 15) and the instant of the first frame (words 17 to 20) is the card during play. The restart that returns to the menu clears the magic of the result block, and the copy at `0x43BFF600` (24 words) keeps the full result for the computer to read afterwards.

## 4. FPS counter history

With the FPS counter on (`DOOM_FPS_HUD`, the default of the interactive image with video, or `HUD=1`; see `docs/en/BUILD.md`), the game writes each value the counter shows to the SDRAM, so the computer can read it over JTAG and compare it with what is on screen. The history starts at `0x43BE0000` (`DOOM_FPS_HIST_ADDR`, which the build can override) and takes 258 words, up to `0x43BE0408`.

| Word | Content |
| ---: | :--- |
| 0 | How many samples were written so far; the game clears it on the first write |
| 1 | The last value shown |
| 2 to 257 | Ring of 256 samples, sample number `n` at word `2 + n % 256` |

Each sample is `(seconds since boot << 16) | fps shown`. The game writes one per second, at the instant the counter closes its 1 s window and starts showing the new value. After 256 samples the ring restarts at word 2, and word 0 keeps counting.

The region is free in the SDRAM map (`scripts/layout.sh` and `docs/en/BOARD.md`). It starts where the cache scratch window ends (`0x43BE0000`) and finishes before the stack (`0x43BEF000` to `0x43BFF000`), the console log ring (`0x43BF0000`), the result block (`0x43BFF000`) and the key box (`0x43BFF400`). The word address is `(0x43BE0000 - 0x40000000) / 4 = 15695872`.

```bash
riscv-tools dump-data fps.mif --start-word 15695872 --words 258   # through riscv-tools
read 15695872 258                                               # in sdram_dbg.tcl
```

Without `DOOM_FPS_HUD` the code is not compiled and the region is not touched.

## 5. Before and after

Measured on the DE2-115, with the FAT32 card and the `SDFS=fatfs` image.

| Item | Before | After |
| :--- | :--- | :--- |
| Choosing the demo | A new image per demo | Key queue, 3 s |
| Flashing the image over JTAG | At every demo | 502 s, once per code change |
| One demo, from the send to the end | About 20 to 30 min with the flash | About 75 s, plus about 20 s for the menu to return |
| Demos in sequence without reflashing | No | Plutonia DEMO1 and DOOM II DEMO3 |

The card weighs on the level load and almost nothing during play.

| Demo | Up to the first frame | During the 1999 frames |
| :--- | :--- | :--- |
| Plutonia DEMO1 | 19,082 blocks, 7.49 s | 465 blocks in 48 calls, 0.14 s |
| DOOM II DEMO3 | 16,894 blocks, 6.59 s | 484 blocks in 37 calls, 0.14 s |

---

Copyright 2026 Insper. Licensed under the [Apache License, Version 2.0](../../LICENSE).
