# DOOM on Insper-RISC-V

🌐 [Português](README.md) · [English](README.en.md)

A port of DOOM to the [Insper-RISC-V](https://github.com/insper-riscv/Insper-RISC-V) RV32IM processor, on the DE0-CV board, with VGA video and a PS/2 keyboard.

The game uses data files called WADs and also runs on Spike, the RISC-V reference simulator, with no board.

## 1. What the repository holds

### 1.1. Code

| Item | Contents |
| :--- | :--- |
| `port/` | Connects the game to the board, with video, keyboard, microSD card and selection menu |
| `patches/` | Performance gains over `doomgeneric`, the portable DOOM engine |
| `platform_doom/` | Copy of the base code of the Insper-RISC-V `doom` platform |

### 1.2. Scripts

| Item | Contents |
| :--- | :--- |
| `fetch.py` | Downloads the engine, the FatFs library, the platform code and the shareware WAD |
| `build.py` | Builds the port inside the `dev_tools` container |
| `run.sh` | Runs a demo on Spike and checks the last frame |
| `scripts/` | Board image and writing, tests, measurements and cache study |

## 2. How to use and test

You need `git`, `curl`, `uv` and `docker`.

### 2.1. On Spike, with no board

```bash
uv run fetch.py && uv run build.py && ./run.sh
```

The run ends with `CRC-32 confere com o gabarito: 67371a4f`.

### 2.2. For the board

After `fetch.py`, this command builds the game that reads the WADs from a FAT32 card:

```bash
PLATFORM_DIR=platform_doom SDFS=fatfs MENU=1 VIDEO=1 INTERACTIVE=1 SD=demand ONDEMAND=1 uv run scripts/image.py
```

To write the board, follow the [installation guide](docs/en/INSTALL.md). It replaces the load commands the script prints.

## 3. Where to start

| I want to | Read |
| :--- | :--- |
| Install the game on the board | [Install on the DE0-CV](docs/en/INSTALL.md) |
| Build and run on Spike | [Build and run](docs/en/BUILD.md) |
| Choose the games and prepare the card | [microSD card modes](docs/en/SDCARD-MODES.md) |
| Learn the keys | [Keys](docs/en/KEYS.md) |
| See every document | [Documentation index](docs/en/README.md) |

To contribute, see the [contributing guide](CONTRIBUTING.en.md).

## 4. License

| Part | License |
| :--- | :--- |
| Code written for this repository | [Apache 2.0](LICENSE) |
| `doomgeneric` engine and the files in `patches/` | GPL, version 2 or later |
| FatFs, by its author ChaN | Its own permissive license, which asks to keep the copyright notice |
| Shareware `doom1.wad` | Its own license, which only allows redistributing the original unmodified package |

The engine, FatFs and the WADs are not versioned here. `fetch.py` downloads what is needed.

The compiled program links the GPL engine with the code in this repository. Whoever distributes it must meet the GPL of the engine, including the license text and the corresponding source code.

---

Copyright 2026 Insper. Licensed under the [Apache License, Version 2.0](LICENSE).
