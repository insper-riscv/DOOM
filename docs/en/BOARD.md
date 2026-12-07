# DOOM on the board (stage D1)

🌐 [Português](../pt-br/PLACA.md) · [English](BOARD.md)

Stage D1 runs the same `-timedemo demo1` as Spike on the `doom` platform of [Insper-RISC-V](https://github.com/insper-riscv/Insper-RISC-V), on the DE0-CV, with no screen. The game runs from SDRAM, the console goes out over the JTAG UART, and the last frame is read back with `dump-ram` and compared with the Spike CRC-32 `67371a4f`.

## 1. Build targets

| Target | Console | Clock | WAD | Use |
| :--- | :--- | :--- | :--- | :--- |
| `spike` (default) | HTIF | Virtual, from `instret` | Embedded in the ELF | Stage D0 golden |
| `layout` | HTIF | Virtual, from `instret` | In the ELF, at `WAD_ADDR` | Validates the board code and memory map on Spike |
| `board` | JTAG UART | The platform `doom_clock.c` | Outside the binary, through `load-ram --wad` | The board binary |

The `layout` and `board` targets compile the same port code with the same address definitions, and differ only in the console, the clock and where the WAD enters. The `board` target copies, at build time, the platform `doom_clock.c` (`Insper-RISC-V/src/cyclone-v/doom/runtime/`, fetched by `fetch.py` at a pinned commit) and uses its `memory_map.h` for the UART address. Nothing of the platform is duplicated in this repository. Another copy of the platform works through `PLATFORM_DIR`, as long as it is inside the project folder, which the container mounts.

## 2. SDRAM map

Every address comes from `scripts/layout.sh`, which `build.py`, `run.sh` and `image.py` read. The SDRAM chip is 64 MiB and starts at `0x40000000`; the game RAM takes the lower 60 MiB, up to `0x43C00000`, and the top 4 MiB are the instruction FLASH.

| Region | Address | Size | Content |
| :--- | :--- | ---: | :--- |
| Image | `0x40000000` | 548,808 B of binary (the default `image.py`), plus the bss right after, within 1 MiB | Code, constants and initial data, and the bss right after |
| WAD | `0x40100000` | 4,196,020 B | `doom1.wad`, loaded by `load-ram --wad --wad-address 0x40100000` |
| Framebuffer | `0x40580000` | 256,000 B | 320x200 32-bit XRGB, fixed for `dump-ram` |
| Heap | `0x405C0000` | up to the stack | The game zone and `malloc` |
| Stack | `0x43BEF000` to `0x43BFF000` | 64 KiB | Free top of the RAM |
| Result | `0x43BFF000` | 64 B | Result block (section 4) |
| Platform words | `0x43BFFBE0` to `0x43BFFFFF` | | `stdout`, `tohost`, `fromhost` and `launch`, from `platform.yaml` |

The WAD sits at `0x40100000` because the image with its bss ends before `0x40100000` (the linker checks it) and because the address matches the example in the platform documentation. The framebuffer and the heap sit above the end of the WAD (`0x404001B4`), with room for a WAD up to 4.5 MiB. The last RAM page (`0x43BFF000`) is the one the data cache ignores, so the result block and the doorbell always reflect the real memory.

The game does not use the platform `stdout` buffer (1 KiB, linear, which would truncate the long output of the game). The console is the UART.

## 3. Console and clock

The UART is the platform JTAG UART (window `0xC0000000`, `RV32_UART_BASE`), with the protocol of the platform `runtime/stdio.c`. The status register is at `+8`, and the program only sends after a host has scanned the UART (bit 17), waiting for queue room for at most 200,000 reads. The console must therefore be open (`riscv-tools console`) for text to appear, and the result itself does not depend on it. The game prints progress every 100 frames and, at the end, repeats the summary every 2 s.

`DG_GetTicksMs` is the one in the platform `doom_clock.c`, from the `time` CSR, at 1,000 ticks per millisecond. The `-timedemo` result does not depend on it, because the demo runs without wall-clock time.

## 4. Result block

At the end of the `-timedemo` the game writes 11 32-bit words starting at `0x43BFF000`, the magic last. It clears the magic at start-up, so an old result never counts.

| Word | Field | Meaning |
| ---: | :--- | :--- |
| 0 | `magic` | `0x53455244` (bytes `DRES`) when the block is complete |
| 1 | `exit` | Game exit code (`-1` at the end of the `-timedemo`) |
| 2 | `crc32` | CRC-32 (IEEE) of the framebuffer, golden `67371a4f` |
| 3 | `frames` | Frames delivered (5065 on Spike) |
| 4 and 5 | `instret` | Retired instructions, low and high part |
| 6 | `per_frame` | Instructions per frame (2,725,483 on Spike) |
| 7 | `fb_addr` | Framebuffer address |
| 8 | `ms` | Milliseconds of `DG_GetTicksMs` at the end |
| 9 and 10 | `cycle` | Cycles, low and high part (with `instret`, gives the CPI) |

## 5. Preparing the board

The full walkthrough, from the `.sof` to the menu on the monitor, is in [INSTALL.md](INSTALL.md). The `doom` platform has the FLASH as a window of the SDRAM and no loader: the BOOT jumps straight to `0x1000`, where `scripts/load_flash.py` writes `doom.bin`. The platform description is in [`docs/en/platform/doom.md`](https://github.com/insper-riscv/Insper-RISC-V/blob/main/docs/en/platform/doom.md) of Insper-RISC-V.

## 6. Commands

`scripts/image.py` builds the `board` target, checks that the binary fits before the WAD, and prints the commands with the values of this map. The full run is as follows, with `INSPER_RISC_V` pointing to an Insper-RISC-V clone.

```bash
uv run fetch.py
uv run scripts/image.py
RT="riscv-tools --root $INSPER_RISC_V --config src/cyclone-v/doom/config.yaml"

$RT load-ram build-board/doom.bin --wad doom1.wad --wad-address 0x40100000
$RT console
$RT dump-ram build-board/result.mif --start-word 15727616 --words 16
$RT dump-ram build-board/fb.mif --start-word 1441792 --words 64000
uv run --no-project scripts/check_result.py build-board/result.mif --frame build-board/fb.mif --png build-board/frame.png
```

`load-ram` clears `launch`, writes the binary and the WAD through the SDRAM debug port, reads each back, and only then writes the magic. `console` and `dump-ram` share the same JTAG cable and do not run at the same time. Leave the console open until the line `DOOM-D0: exit=-1 frames=... frame_crc32=...` appears, stop it with Ctrl-C, and read the dumps. `check_result.py` checks the magic and the block `crc32` against Spike and, with the framebuffer, recomputes the CRC-32 of the bytes read and writes the PNG of the last frame.

The `--start-word` of `dump-ram` is the distance to the SDRAM base in words, `(address - 0x40000000) / 4`, in decimal: 15727616 for the result and 1441792 for the framebuffer, which has 64,000 words. Reading the framebuffer over JTAG takes a few minutes.

## 7. What was verified without the board

| Check | Result |
| :--- | :--- |
| `spike` target | CRC-32 `67371a4f`, 5065 frames, equal to the golden |
| `layout` target on Spike | Same code and board map (WAD at `0x40100000`, framebuffer at `0x40580000`, heap at `0x405C0000`, stack up to `0x43BFF000`): CRC-32 `67371a4f`, 5065 frames |
| `board` target | Builds with `-Wall -Wextra -Werror` in `dev_tools` (GCC 16.1, picolibc), 548,808 bytes, no `div` in the clock |
| GHDL simulation of the `doom` platform | See section 8 |

## 8. GHDL simulation

The `doom_sim_test` top runs the `board` binary with the real BOOT_MEMORY and the real bank A loader. The `scripts/sim/doom_image_run.py` test reads the JTAG UART like the board console and is independent of the C program testbench of Insper-RISC-V.

| Step | Command, at the Insper-RISC-V root, in the `dev_tools` container |
| :--- | :--- |
| Images (BOOT_MEMORY, FLASH with the loader, SDRAM with the binary and the doorbell at `0x40080000`) | `PYTHONPATH=. uv run --no-project --python /opt/riscv-tools/riscv-tools/bin/python ../DOOM/scripts/sim/gen_sim_images.py ../DOOM/build-board/doom.bin ../sim/nowad` |
| Test | Copy `doom_image_run.py` to `tests/python/unittests/rtl/`, create the `DoomImageRun` entry in `tests.json` (`cases` equal to `tests.python.unittests.rtl.doom_image_run:cases`, the three files above as `BOOT_MEMORY_FILE`, `ROM_FILE` and `SDRAM_FILE`) and run `uv run python tests/python/runner.py DoomImageRun`, with `DOOM_RUN_CYCLES` and `DOOM_EXPECT` in the environment |

Result obtained, with the Insper-RISC-V submodules at `main` and `doom_sim_top.vhd` ported to the new format (see section 9):

| Measure | Value |
| :--- | :--- |
| Speed | About 24,000 base-clock cycles per second, or 8,000 core cycles (the core runs at a third of the base clock) |
| Loader | The BOOT_MEMORY checks bank A, the loader consumes the doorbell (word cleared) and jumps to `0x40000000` |
| First image instruction | `auipc sp` sets `sp` to `0x43BFF000`, the stack top of the map |
| `.data` copy and bss clear | The picolibc crt0 `memset` is a byte loop, with one byte store per iteration out to SDRAM, and takes over 8 million core cycles (over 5 minutes of GHDL), with the `pc` still in it at both sample points (4 and 8 million cycles) |
| UART text | None in that window: the game banner comes after the bss clear, out of practical reach of GHDL |

The simulation thus proves the chain BOOT_MEMORY, loader, jump and start of the real binary image, but reaches neither the console nor the end of the `-timedemo`, which are board proofs. On the board the bss clear takes about 0.1 s.

## 9. Proposals for Insper-RISC-V

1. Reserve the result block in `platform.yaml` (`reserved.result: {base: 0x43BFF000, size: 64}`) and generate it in `memory_map.h` (`RV32_DOOM_RESULT_ADDR`), instead of a fixed address in `scripts/layout.sh`.
2. Bring `doom_sim_top.vhd` to the new configuration format (the one in PR #152 still uses `ROM_EXTERNAL`, `RAM_EXTERNAL` and `PERIPH_SLOTS`, which the generated package no longer has) and update the `sim.vhdl_sources` list of the platform and of `DoomSimTop` (`Peripherals/src/GPIO/soc/gpio_pkg.vhd` is missing). The submodule pointers of `main` are also behind the submodules (the `main` core of Insper-RISC-V has no `i_ext_error`, which the simulation top uses).
3. Optional, for the D4 measurement, a command that waits for the result magic (`wait-ram`), so the console need not stay open during the run.

## 10. Risks of the first run

| # | Risk | Effect | How to recognise it |
| :--- | :--- | :--- | :--- |
| 1 | Duration: about 13.8 billion instructions | At a CPI between 2 and 4 at 77 MHz, 6 to 12 minutes or more | Progress every 100 frames on the console |
| 2 | Frame count different from Spike | The opening screen wipe depends on the clock, so `frames` may differ from 5065 without changing the CRC-32 of the last frame | Compare only `crc32` |
| 3 | Corrupted image in SDRAM or on read | Different CRC-32 | `load-ram` checks the read-back; a different CRC with a correct read-back points to a core bug |
| 4 | Console never scanned | No text on screen | The result block still holds |
| 5 | Instruction cache | The loader runs `fence.i` before the jump | A hang right at the start, with no text |

## 11. CPI measurement by frame windows

With `MEASURE=1` at build time (`layout` and `board` targets), `DG_DrawFrame` stores, every 100 delivered frames, a snapshot of `cycle`, `instret` and, on the board, the nine Zihpm event counters (indexes 3 to 11: mul/div stall, external RAM wait, taken branch, misaligned access, instruction cache miss, data cache miss, FLASH wait, load-use stall and fused operation) in the block of `scripts/layout.sh` (`MEASURE_ADDR`, 0x43000000, 64 B header and 64 snapshots of 64 B). With the menu (`MENU=1`), `scripts/wads.py` computes the WAD map and the `wads.env` it writes takes effect in the build, with the block at 0x43780000, just above the end of the area for the WADs, the framebuffer and the heap. `MEASURE_STOP=N` ends the game when frame N is delivered. A build without `MEASURE` is identical to the previous one.

```bash
MEASURE=1 MEASURE_STOP=400 uv run scripts/image.py
# after load-ram and the run:
riscv-tools --root "$INSPER_RISCV" --config src/cyclone-v/doom/config.yaml dump-ram build-board/meas.mif --start-word 12582912 --words 1040
uv run --no-project scripts/measure_report.py build-board/meas.mif
```

The `--start-word` of 12582912 is the one for `0x43000000`, the build without the menu. With `MENU=1` the block is at `0x43780000`, and the `--start-word` is 14548992.

On Spike (`TARGET=layout MEASURE=1`) the CRC-32 of the last frame stays `67371a4f` and the instructions per frame are 2,725,513 (2,725,483 without `MEASURE`).

## 12. Indexed video and PS/2 keyboard

With `VIDEO=1` at build time (`layout` and `board` targets), doomgeneric is built with `CMAP256`: the game delivers 320x200 palette index bytes, the native DOOM format, instead of 32-bit XRGB. The `board` target then drives the `VIDEO` peripheral (window at `0x80100000`) and the `KBD` (`0x80007000`) of the `doom` platform, and the `layout` target only computes the CRC-32 of the frames, so Spike serves as the reference.

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `VIDEO` | 0 | 1 enables the indexed framebuffer and, on the `board` target, the VIDEO and the KBD |
| `INTERACTIVE` | 0 | 1 runs `doom -iwad doom1.wad` (title, menu, game and attract demo) instead of `-timedemo demo1` |
| `VSYNC` | 1 | 0 removes the wait for the start of the vertical blanking before writing the frame (with `MEASURE=1` the default is 0) |
| `VCRC_FRAMES` | 32 | How many initial frames keep the CRC-32 of the indexes and of the palette (with `MEASURE=1` the default is 0) |
| `FB_SCRATCH` | 0 | 1 puts the indexed frame in the data cache scratch window (section 12.6) |
| `PROFILE` | 0 | 1 adds to the 5 s line a `[PERFIL]` line with the kcycles and kinstructions per frame of each region of `DG_DrawFrame` (copy, preparation, vsync, write and the rest) |

### 12.1. Video

| Item | Value |
| :--- | :--- |
| Frame | `DG_DrawFrame` copies the 16,000 words of `DG_ScreenBuffer` to `0x80120000` with word stores, four pixels each, with no read before the write |
| Palette | 256 words at `0x80100400`, written when DOOM calls `I_SetPalette` (`palette_changed`) and on each menu screen. The format depends on the board (section 12.1.1) |
| Synchronization | The frame is written only after the VIDEO frame counter (`+8`) changes, that is, at the start of the vertical blanking; the write is faster than the scan-out and does not tear the image |
| Enable | The control register (`+0`) receives 1 after the first frame |

#### 12.1.1. Color channel width

Bits 23:16 of the VIDEO format register (`+16`) tell how many bits each color channel has on the board, and the game builds the palette word with that width. The same `doom.bin` image serves both boards.

| Board | Bits per channel | Palette word | Value of each channel |
| :--- | ---: | :--- | :--- |
| DE0-CV | 4 | RGB444, red in bits 11:8 | The high 4 bits of the 8-bit channel |
| DE2-115 | 8 | RGB888, red in bits 23:16 | The 8 bits of the channel |

A field of zero or above 10 counts as 4 bits. The statistics block, the Spike `MENUDUMP` and the color choice of the HUD and of the logo always use the RGB444 form, so the CRC-32 values are the same on both boards. The word computation has a test that runs on the computer.

```bash
gcc -std=gnu17 -Wall -Wextra -Werror -Iport scripts/test_palette.c -o test_palette && ./test_palette
```

### 12.2. Keyboard

The set 2 decoder (`port/doom_kbd.c`) handles the `E0` prefix, the `F0` break, typematic repeat (an already pressed key raises no new event) and drops `00`, `FA`, `AA`, `FE` and `FF`. Events enter a 64-entry queue and `DG_GetKey` polls the KBD at each call. An overflow of the 16-byte KBD queue releases all keys.

| Key | Game action |
| :--- | :--- |
| W and S | Move forward and back |
| A and D | Strafe left and right |
| Left and right arrows | Turn the camera |
| Up and down arrows | No function in the game |
| E | Use, open doors and switches |
| Space, left or right Ctrl | Fire |
| Shift | Run |
| Alt (with the left and right arrows) | Strafe |
| In menus: W, S, A, D and E | Up, down, left (lowers a slider), right (raises it) and confirm (like Enter) |
| In menus: the four arrows, Enter, Esc | Navigate and choose, as usual |
| In menus: Y, N and the other letters | Confirmations and DOOM shortcuts (N, O, L, Q...) unchanged |
| Typing a save name | Every letter, WASD and E included |
| Tab, Backspace, F1 to F12 | Map, erase, the DOOM keys |
| Letters, digits, `-`, `=`, comma and period | ASCII, as the menus (`y` and `n`), save names and cheats expect |

The movement and use letters, and the space for fire, are the ASCII the decoder delivers. The game reads them as `key_up`, `key_down`, `key_strafeleft`, `key_straferight`, `key_use` and `key_fire`, replaced in `I_InitInput` (`__wrap_I_InitInput`, after `M_LoadDefaults`). That is why the letters keep working in text entry. The decoder detects the active menu with `menuactive` (doomstat.h) and save-name typing with `saveStringEnter` (m_menu.c): with the menu active and no typing, W, S, A, D and E become `KEY_UPARROW`, `KEY_DOWNARROW`, `KEY_LEFTARROW`, `KEY_RIGHTARROW` and `KEY_ENTER` when the key is pressed, and the release delivers the same key as the press, so opening or closing the menu with a key held leaves nothing stuck.

The decoder test runs on the computer: `gcc -std=gnu17 -Wall -Wextra -Werror -DDOOM_KBD_HOST_TEST -Idoomgeneric/doomgeneric -Iport scripts/test_kbd.c port/doom_kbd.c -o test_kbd && ./test_kbd`.

### 12.3. Monitoring over the JTAG UART

Every 5 s the game prints a line with the frames per second of the window, the total frames, how many times the palette was written, the keys pressed and released and the log of the events received (`+75e` is the up arrow pressed, `-75e` released, `e` marks the extended prefix), and a second one with the CRC-32 of the indexes of frames 1, 2, 4, 8, 16 and 32 and that of the palette.

The same content stays in SDRAM, in the statistics block of `scripts/layout.sh` (`VSTAT_ADDR`, `0x43BFF100`, `dump-ram` word 15727680, with the header and the CRC pairs described in `port/doom_video.h`), for whoever reads without an open console.

### 12.4. Spike reference

On Spike (`TARGET=layout VIDEO=1`), the CRC-32 of the last frame of `-timedemo demo1` over the 64,000 indexes is `7b28220e`, with 5065 frames and 873,609 instructions per frame (against 2,725,483 for XRGB). With `INTERACTIVE=1` the first 32 frames are the title screen, with CRC-32 `b6290c41` and palette `bc869b57`, and the board must print the same values.

### 12.5. Game restart

With `INTERACTIVE=1` the program has a clean restart: it restores `.data` from the copy taken at the start of `main` (`DOOM_DATA_BACKUP_ADDR`, `0x43800000`) and jumps to `_start`, which clears the bss and calls `main` again. The WAD and the binary are already in SDRAM and nothing is reloaded. Three paths lead to it.

| Cause | UART message |
| :--- | :--- |
| Quit Game from the menu (`I_Quit` is wrapped with `--wrap`, because the original returns to the game over the already freed video) | `[DOOM] Quit Game: reiniciando o jogo (titulo e menu)` |
| Program end by error (`I_Error`, `exit`), after 3 s | `[DOOM] fim do programa (codigo N): reiniciando em 3 s` |
| Inactivity | `[DOOM] Inatividade de 15 min: reiniciando o jogo` |

Inactivity counts, by the game clock (`DG_GetTicksMs`), the time without any keyboard byte (key pressed, released or repeated). After `DOOM_IDLE_RESET_MS` (15 min, or `IDLE_MS=N` in ms on `build.py`), the game restarts if it is in a game, an open menu, an intermission or the finale. On the title screen and in the attract demo, with the menu closed, it does nothing. The count starts at the first frame of each boot, so it never fires during boot.

On Spike, `IDLE_MS=20000 TESTKEYS=3 VIDEO=1 INTERACTIVE=1 TARGET=layout` opens the menu at frame 300 and presses a key at frame 900: the game restarts 20 s after the last key (at 16.6 s of clock, it restarts at 36.6 s) and not 20 s after the menu opened.

### 12.6. Frame in the data cache scratch memory

With `FB_SCRATCH=1` (default 0), the indexed 320x200 frame (`DG_ScreenBuffer`, 64,000 B) leaves the SDRAM and lives in the data cache `scratch` window, at `FB_SCRATCH_ADDR` (`0x43BD0000`, in `scripts/layout.sh`). The roughly 100 thousand 1-byte per-pixel writes of `R_DrawColumn` and `R_DrawSpan` stay inside the cache and do not reach the SDRAM. The build only changes the address that already goes in through `-DDOOM_FB_ADDR`; no file under `port/` changes, and without `FB_SCRATCH` the build is identical to the previous one.

| Item | Value |
| :--- | :--- |
| Targets | `layout` and `board`, with `VIDEO=1` (the 256,000 B XRGB frame does not fit) |
| Window | `0x43BD0000` to `0x43BDFFFF`, 64 KiB, of which the frame uses 64,000 B |
| `platform.yaml` | `scratch_kib: 64` and `scratch_base: 0x43BD0000` |
| Platform rules | The base is a multiple of the size (`dcache.vhd` rule) and the window does not cover the result block (`0x43BFF000`); the stack (`0x43BEF000` to `0x43BFF000`) stays outside it |
| Effect on `dump-ram` | The frame is no longer in the SDRAM, so a framebuffer `dump-ram` does not read it; the frame CRC-32 is still in the result block and on the JTAG UART |

The `doom` platform must be synthesized with the 64 KiB scratch; without it the address falls in plain SDRAM and the game runs, but without the gain. The `platform.yaml` change lives in the Insper-RISC-V repository.

Measurement on the DE2-115, 100 MHz core, SDRAM at 133.333 MHz with CL2, DOOM II `demo3` up to frame 2400, no vsync, image with the PC sampler on in both (cost of about 2.5% in each):

| | Before (frame in SDRAM) | After (`FB_SCRATCH=1`) |
| :--- | ---: | ---: |
| Result block time | 73,331 ms | 69,218 ms (-5.6%) |
| Frame CRC-32 (result block) | 3901344716 | 3901344716 |
| Logic elements (LEs) | 26,479 | 26,018 |
| Memory bits | 1.41 M | 1.67 M |
| Timing at 100 MHz | | 5 of 6 seeds close (1, 2, 3, 6, 11); seed 13 in progress |

The profile that motivated the change gives `R_DrawColumn` 36.8%, `R_StoreWallRange` 18.6% and `R_DrawSpan` 10.9% of the time. The DE0-CV was not measured.

## 13. Game menu and your own WADs

With `MENU=1` (which needs `VIDEO=1` and `INTERACTIVE=1`) the board shows a DOOM-style menu before the game, to choose among the WADs the user supplied. The build uses the WADs of a folder the user points to, in place of the shareware `doom1.wad`.

### 13.1. Pointing to the WADs

```bash
uv run fetch.py --wad-dir /path/to/the/wads
```

`fetch.py` stores the folder in `.wad-dir`, does not download `doom1.wad`, and lists what it found. The search goes up to four levels down, ignoring case, for `doom.wad`, `doom2.wad`, `plutonia.wad`, `tnt.wad` and the Master Levels WADs (those in a `master` folder, with the `DOOM2.MAP` that gives the map of each one). Without `--wad-dir`, `fetch.py` downloads the shareware as before. The `WAD_DIR` variable has the same effect for a one-off build.

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `WAD_DIR` | the folder in `.wad-dir` | Folder of the WADs |
| `WAD_SET` | `doom doom2 plutonia master` | Games in the menu, in order: `doom`, `doom2`, `plutonia`, `tnt` and `master` |
| `MENU` | 0 | 1 turns the menu on |

Master Levels uses `doom2.wad` as its base, so `master` needs `doom2` in `WAD_SET`.

### 13.2. How much fits in the SDRAM

The WADs sit in sequence from `0x40100000`, each aligned to 4 KiB, in a single file `build-board/wads.bin`. The framebuffer and a 7 MB heap follow them and must end before `0x43780000`. `scripts/wads.py` computes the map and refuses a set that does not fit, saying what to drop.

| Set | Size of the WADs | Fits |
| :--- | ---: | :--- |
| `doom doom2 plutonia master` | 48.2 MB | Yes |
| `doom doom2 tnt master` | 49.0 MB | Yes |
| `doom doom2 plutonia tnt` | 62.6 MB | No |

### 13.3. Loading and using it

```bash
MENU=1 VIDEO=1 INTERACTIVE=1 uv run scripts/image.py
```

The board image is built with `-O3 -funroll-loops -flto` by default (the `OPT` variable picks another level). On the Spike timedemo with `VIDEO=1` this cuts the instructions per frame from 873,609 (`-O2`) to 839,983 (3.8 %), with the same frame CRC-32. `image.py` prints the usual commands, with `--wad build-board/wads.bin --wad-address 0x40100000`: the load is a single one, and the game finds each WAD by name in a table the build embeds.

The menu uses the art of the first WAD (background, skull and font). The arrows or W and S move, Enter, E or space choose, and Esc goes back. Choosing a game opens DOOM with its `-iwad`. Choosing a Master Levels map opens DOOM II with that map's WAD and `-warp` to the right map, as the package's loader does. When the game exits (Quit Game, end by error or inactivity), the program restarts and returns to the game choice menu. The End Game of the DOOM menu (Esc) does not restart the program: it leads to the title screen of the current game.

### 13.4. Checking the menu on Spike

```bash
./scripts/menu_test.sh
```

The script builds the `layout` target with a key script (`MENU_SCRIPT`: `u` and `d` move up and down, `l` and `r` change column, `e` chooses, `b` goes back, `p` saves the screen), runs it on Spike, checks the choice returned and writes the screens to `build-layout/menu-png/`. With `MENU_STOP=0` the game continues after the choice and opens the chosen WAD.

---

Copyright 2026 Insper. Licensed under the [Apache License, Version 2.0](../../LICENSE).
