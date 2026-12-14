# microSD card modes

🌐 [Português](../pt-br/MODOS-DO-CARTAO.md) · [English](SDCARD-MODES.md)

This document describes the two ways to read the WADs, the data files of the games, straight from the microSD card.

## 1. Choosing the games and the mode

With `SD=demand ONDEMAND=1` the WADs stay only on the card, and the game reads each data block (lump) when it needs it, without copying the WADs to the SDRAM. The `SDFS` variable says how the card is organized and applies to `build.py` and `scripts/image.py`. Choosing the games with `WAD_SET` is described in [BOARD.md](BOARD.md), section 11.1.

| `SDFS` | Name | Card | Prepared by |
| :--- | :--- | :--- | :--- |
| `raw` (default) | `sdcard_direct_mapped` | The file `wads.bin` written raw from a fixed sector, with no file system | `scripts/wads.py` packs and `scripts/sdwrite.py` writes |
| `fatfs` | `sdcard_FatFs` | A regular FAT32, with the WADs as files | The operating system file manager |

## 2. Raw card (`SDFS=raw`)

```bash
PLATFORM_DIR=platform_doom WAD_DIR=/path/to/wads WAD_SET="doom doom2 plutonia tnt master" \
  MENU=1 VIDEO=1 INTERACTIVE=1 SD=demand ONDEMAND=1 uv run scripts/image.py
uv run --no-project scripts/sdwrite.py --target /dev/mmcblk0
```

On a card that already has a partition, `sdwrite.py` refuses to write and asks for `--destroy-existing`. This option clears the partition table, so the card stops being a FAT32. The game finds the sector of each WAD from the index written on the card.

## 3. FAT32 card (`SDFS=fatfs`)

```bash
uv run fetch.py
PLATFORM_DIR=platform_doom SDFS=fatfs MENU=1 VIDEO=1 INTERACTIVE=1 SD=demand ONDEMAND=1 uv run scripts/image.py
```

This form needs no `WAD_DIR`, `wads.py` or `sdwrite.py`. `fetch.py` downloads the FatFs R0.15a library from the author site (ChaN), with the SHA-256 checked, and `build.py` compiles it with the game.

Formatting and copying the WADs are described in [SDCARD-FATFS.md](SDCARD-FATFS.md). Use a cluster of 32 KB or larger, the default for cards of 32 GB and up. For Master Levels, the folder can be `MASTER` or `MASTER/WADS`.

The menu shows only what it finds on the card. Names follow the 8.3 format, with no difference between upper and lower case. The `DOOM2.MAP` on the card says which DOOM II map each Master Levels level replaces. Without the file, the table built into the game applies, equal to the one of the original package.

## 4. Comparing the two forms

| Item | Raw | FatFs |
| :--- | :--- | :--- |
| Preparing the card | Pack and write with a script, with the card dedicated to the game | Copy files; the card stays usable for other things |
| Changing or adding a WAD | Rewrite the whole `wads.bin` | Copy or delete the file |
| Rebuild when the WADs change | Yes, because the table is in the image | No |
| Code in the image | Baseline | About 16 KB more, from FatFs and the disk layer |
| Data memory (bss) | Baseline | About 2 KB less |
| Blocks per lump of $n$ bytes | $\lceil n/512 \rceil$ plus one | The same, plus about one FAT table block per open file every 128 clusters |
| Opening a WAD | No block | About 4 blocks for a 12 MB WAD with 32 KB clusters |
| Small reads alternating between distant sectors | 8-sector cache | One sector per open file, with more rereads |

## 5. The FatFs library

FatFs is by ChaN and has its own permissive license, free for commercial and open projects, which asks to keep the copyright notice in the source code. The text is in `fatfs/LICENSE.txt` after `fetch.py`, and the library is not versioned in this repository.

The game configuration is `port/ffconf.h`.

| Option | Value |
| :--- | :--- |
| Access | Read-only |
| File system | FAT, without exFAT |
| Names | 8.3 format |
| Drives and clock | One drive, no clock |
| `FF_USE_FASTSEEK` | On; the cluster map makes `f_lseek` independent of the WAD size |

---

Copyright 2026 Insper. Licensed under the [Apache License, Version 2.0](../../LICENSE).
