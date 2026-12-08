# FAT32 microSD card for `sdcard_FatFs`

🌐 [Português](../pt-br/CARTAO-FATFS.md) · [English](SDCARD-FATFS.md)

This guide prepares an ordinary card, formatted as FAT32, with the WADs as files. It is the `SDFS=fatfs` version of DOOM on the DE0-CV. The raw card (`sdcard_direct_mapped`) uses another format and another game image, and this guide does not cover it.

## 1. What must be on the card

Everything in the root of the card, with these names (upper or lower case, it makes no difference, and always in the 8.3 format):

| On the card | Source file (folder of the base DOOM) |
| :--- | :--- |
| `DOOM.WAD` | `DOOM.WAD` |
| `DOOM2.WAD` | `doom2/DOOM2.WAD` |
| `PLUTONIA.WAD` | `plutonia/PLUTONIA.WAD` |
| `TNT.WAD` | `tnt/TNT.WAD` |
| `MASTER/` (folder) | the 20 levels of `master/wads/` and the file `master/DOOM2.MAP` |

Master Levels shows up in the menu only together with `DOOM2.WAD`. The menu shows only what it finds on the card.

## 2. Format as FAT32

Formatting erases the whole card. Confirm that the chosen device is the card and not a disk of the computer.

| System | How |
| :--- | :--- |
| Windows | Right-click the card, Format, file system FAT32, allocation unit size 32 KB. For cards above 32 GB Windows does not offer FAT32, so use the `guiformat` program or `diskpart` with `format fs=fat32 unit=32768 quick` |
| macOS | Disk Utility, Erase, format MS-DOS (FAT), scheme Master Boot Record |
| Linux | `lsblk` to find the device, then `sudo mkfs.vfat -F 32 -s 64 -n DOOM /dev/sdX1` (`-s 64` is a 32 KB cluster) |

A cluster of 32 KB or more keeps the FAT table short, which helps read speed. A card with or without an MBR partition table works.

## 3. Copy the files

1. Copy `DOOM.WAD`, `DOOM2.WAD`, `PLUTONIA.WAD` and `TNT.WAD` to the root of the card.
2. Create the `MASTER` folder in the root.
3. Copy into it the 20 files of `master/wads/` and `DOOM2.MAP`.
4. Eject the card through the system (do not pull it out), so the system writes everything.

## 4. Check before taking it to the board

| Check | Expected result |
| :--- | :--- |
| Size of `DOOM.WAD` | 12,408,292 bytes |
| Size of `DOOM2.WAD` | 14,604,584 bytes |
| Size of `PLUTONIA.WAD` | 17,420,824 bytes |
| Size of `TNT.WAD` | 18,195,736 bytes |
| Files in `MASTER` | 20 `.WAD` levels plus `DOOM2.MAP` |
| File system | FAT32 |

## 5. On the board

The card goes into the slot of the DE0-CV, with the board powered off or with care. The game image for FatFs is written by the computer connected to the board over JTAG (not by this card). If the menu does not show a game, the most likely cause is a file name outside the 8.3 format or a `MASTER` folder in the wrong place.

---

Copyright 2026 Insper. Licensed under the [Apache License, Version 2.0](../../LICENSE).
