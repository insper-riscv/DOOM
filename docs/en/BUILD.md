# Build and run on Spike

🌐 [Português](../pt-br/BUILD.md) · [English](BUILD.md)

Port of `doomgeneric` (GPL-2.0) to `-march=rv32im -mabi=ilp32`, with no A, no C and no floating-point unit, running on Spike with the v1.9 shareware WAD embedded.

## 1. Getting the sources and the WAD

```bash
uv run fetch.py
```

The script runs these steps on the host, which needs `git`, `curl`, `unzip` and `docker`.

1. It clones `github.com/ozkl/doomgeneric` into `doomgeneric/` at commit `e257a09527062bfb986b6e5e0780839b6cbd5b71` and applies, in order, `patches/doomgeneric-speed.patch`, `patches/doomgeneric-speed2.patch` and every `patches/doomgeneric-speed3-*.patch`, in alphabetical order.
2. It downloads FatFs R0.15a into `fatfs/`, with the SHA-256 checked.
3. It downloads the `doom` platform runtime of Insper-RISC-V, at the pinned commit, into `Insper-RISC-V/`.
4. Without `--wad-dir`, it downloads the shareware `doom1.wad` from `github.com/Doom-Utils/shareware-collection` (folder `Doom 1.9`) to `doom1.wad` and checks its SHA-256 and SHA-1, which follow in the table.

| Item | Value |
| :--- | :--- |
| Size | 4196020 bytes |
| SHA-256 | `1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771` |
| SHA-1 | `5b2e249b9c5133ec987b3ea77596381dc0d6bc1d` |

The WAD and doomgeneric are not versioned. The v1.8 WAD from `libsdl.org` does not work, because `demo1` is from version 1.9.

## 2. Building

```bash
uv run build.py
```

The script runs in the `ghcr.io/insper-riscv/dev_tools:latest` container and produces `build/doom.elf`.

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `MODE` | `single` | `single` (one WAD, no menu or card) or `sd` (menu and WADs on the card, for the board); see section 2.1 |
| `OPT` | `-O2` | Optimization level |
| `TARGET` | `spike` | `spike`, `layout` or `board` (see [BOARD.md](BOARD.md)) |
| `PLATFORM_DIR` | `Insper-RISC-V/src/cyclone-v/doom` | Folder of the `doom` platform, `board` target only |
| `OUT` | `build` (`build-$TARGET` for the other targets) | Output folder |
| `HUD` | the value of `INTERACTIVE` | `1` draws the fps counter in the screen corner, only with `VIDEO=1`; without the variable, the counter appears only with `INTERACTIVE=1` and never with `MEASURE=1`. `HUD=1` with `MEASURE=1` shows the counter in the menu demos too (`MODE=sd`), but the counter is drawn in the frame and changes the CRC-32 of the last frame; `force` is the same as `1`. `HUD=0` turns it off. The counter records what it shows in a history in the SDRAM (`docs/en/DEMOS-JTAG.md`, section 4) |
| `WAD_SET` | `doom doom2 plutonia master` | Menu games, with `MENU=1`; `bench.py` uses another default (see [BENCHMARK.md](BENCHMARK.md)) |
| `MENU_AUTO` | 0 | `1`, with `MENU=1`, picks the game `MENU_AUTO_GAME` without a keyboard and runs the `-timedemo` of `MENU_AUTO_DEMO` |
| `MENU_AUTO_GAME` | 0 | Position of the game in the menu (0 is the first) |
| `MENU_AUTO_DEMO` | `demo1` | Demo of the `-timedemo`, `demo1` to `demo3` |
| `RAM_ORIGIN` | `0x40000000` | Data memory origin |
| `RAM_LENGTH` | `0x04000000` | Data memory length (64 MiB) |
| `DEV_TOOLS_IMAGE` | `ghcr.io/insper-riscv/dev_tools:latest` | Container image |

To run already inside a `dev_tools` container with the project folder at `/w`, set `DOOM_IN_CONTAINER=1`.

### 2.1. The two modes

The `MODE` variable chooses how the game is built. It only sets defaults, and any other variable you write overrides them. The menu is the game selection screen, and the WAD is the data file of a game.

| Mode | Purpose | What it turns on |
| :--- | :--- | :--- |
| `single` (default) | A single WAD, the shareware `doom1.wad`, to run the demos, measure, debug and optimize | Only the target (`TARGET`); with `MODE=single` written, `MENU`, `SD`, `SDFS`, `ONDEMAND`, `MENU_AUTO` and `MENU_SCRIPT` are errors |
| `sd` | Every WAD on the microSD card, with the menu, on the board | `TARGET=board`, `MENU=1`, `VIDEO=1`, `INTERACTIVE=1`, `SD=demand` and `ONDEMAND=1`; `SDFS=fatfs` chooses the FAT32 card |

```bash
uv run build.py && ./run.sh                    # single on Spike
TARGET=layout MEASURE=1 uv run build.py        # single with the time per frame
MODE=sd MENU=1 SDFS=fatfs uv run scripts/image.py   # sd, for the board
```

The `single` mode on Spike runs with no board. Measuring the time per frame (`MEASURE=1`) exists in the `layout` and `board` targets.

## 3. Running on Spike

```bash
./run.sh
```

The run executes `doom -iwad doom1.wad -timedemo demo1`, writes the output to `build/spike.out` and `build/spike.err`, and fails if the CRC-32 of the last frame differs from the golden value.

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `TARGET` | `spike` | `spike` or `layout`; the `board` target does not run on Spike |
| `OUT` | `build` (`build-$TARGET` on `layout`) | Folder of `doom.elf` and of the output |
| `EXPECTED_CRC32` | `67371a4f` | CRC-32 of the last frame the run has to print; a `VIDEO=1` build asks for `7b28220e` |

## 4. Reference result

| Measure | Value |
| :--- | :--- |
| Termination | `-timedemo` prints `timed 5026 gametics in 4833 realtics` and exits |
| Frames delivered to `DG_DrawFrame` | 5065 |
| Retired instructions | 13817333080 |
| Instructions per frame (average between first and last) | 2725483 |
| CRC-32 of the last frame (320x200 32-bit XRGB, bytes in memory order) | `67371a4f` |
| Reproducibility | Two runs produce identical output |

The virtual clock counts 100000 instructions per millisecond (100 MHz at 1 instruction per cycle), so the `fps` printed by the game (36.4) holds only for that model.

## 5. Binary format and addresses

| Item | Value |
| :--- | :--- |
| Format | RISC-V ELF32, loaded by Spike |
| Instruction memory (code, constants, initial values of `.data` and, on `spike`, the WAD) | from `0x1000`, length `INSTR_LENGTH` |
| Data memory (data, bss, heap and stack) | origin `RAM_ORIGIN`, length `RAM_LENGTH` (`0x40000000` and 64 MiB) |
| `.text` / `.rodata` / `.wad` / `.data` / `.bss` | 243176 / 102472 / 4196020 / 59796 / 244056 bytes |
| Stack | 64 KiB at the top of the data memory |
| Origin and length | symbols `RAM_ORIGIN` and `RAM_LENGTH` in `port/link.ld`, defined only there |

## 6. Port layout

| File | Role |
| :--- | :--- |
| `port/doom_platform.c` | The `DG_*` functions, the virtual clock, frame counting and the CRC-32 (single framebuffer conversion point) |
| `port/doom_wad_mem.c` | In-memory WAD backend using `memcpy`, with no `open`, `read` or `lseek` |
| `port/doom_runtime.c` | Console output over the Spike HTIF or the JTAG UART (`DOOM_CONSOLE_UART`), filesystem stubs, `_exit` with the summary and the result block, and `main` |
| `port/link.ld` | Linker script of the instruction and data memories, with the WAD and the heap at fixed addresses in the `layout` and `board` targets |
| `scripts/layout.sh` | Single source of the board SDRAM map |
| `scripts/image.py` | Builds the board image and prints the commands to use it |
| `scripts/load_flash.py` | Writes the game into the board instruction memory |
| `scripts/check_result.py` | Checks the result read from the board |
| `scripts/benchmark/` and `scripts/cache_estudo/` | Performance measurement and cache study |
| `scripts/vp_test/` and `scripts/sim/` | Video and keyboard test, and GHDL simulation |

---

Copyright 2026 Insper. Licensed under the [Apache License, Version 2.0](../../LICENSE).
