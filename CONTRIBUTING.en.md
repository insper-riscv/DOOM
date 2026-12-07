# Contribution Guide

🌐 [Português](CONTRIBUTING.md) · [English](CONTRIBUTING.en.md)

This document defines the contribution rules for the `DOOM` repository, the port of DOOM to the Insper-RISC-V processor. The per-language code rules are those of the organization's [contribution guides](https://github.com/insper-riscv/.github/tree/main/contributing), and this document adds what is specific to this repository.

## 1. Guides per Language

The repository contains code in the languages below, and each one follows the matching guide.

| Language | Where it appears | Guide |
| :--- | :--- | :--- |
| C | `port/`, `platform_doom/runtime/`, `scripts/` | [c.md](https://github.com/insper-riscv/.github/blob/main/contributing/en/c.md) |
| Bash | `fetch.sh`, `build.sh`, `run.sh`, `scripts/*.sh` | [bash.md](https://github.com/insper-riscv/.github/blob/main/contributing/en/bash.md) |
| Python | `scripts/*.py` and subfolders | [python.md](https://github.com/insper-riscv/.github/blob/main/contributing/en/python.md) |
| Markdown | `README`, `CONTRIBUTING` and `docs/` | [markdown.md](https://github.com/insper-riscv/.github/blob/main/contributing/en/markdown.md) |

The organization's common rules apply to the whole repository.

| Rule | Specification |
| :--- | :--- |
| Language | Identifiers in English; comments and documentation in Portuguese, with an English version mirrored in the `README` and `CONTRIBUTING` files |
| Suppressions | Tags that silence a tool (`noqa`, `type: ignore`, `nosec`, `NOLINT`, `shellcheck disable`) are forbidden; the root cause is fixed |
| Secrets | Never in code, in a versioned `.env` or on the command line |
| Python | Always `uv` (`uv run`, `uvx`); direct `python`, `python3` and `pip` are forbidden |

## 2. Repository Rules

| Rule | Specification |
| :--- | :--- |
| Third-party code | `doomgeneric` and the WAD are downloaded by `fetch.sh` and never versioned; changes to `doomgeneric` enter as `.patch` files in `patches/` |
| License | The repository code is Apache 2.0; the binary that joins the game and the platform layer is GPL-2.0 |
| Behavior | A pull request about style, names or documentation does not change behavior; the game keeps building and running in the test of section 3 |
| Pull request | Opened against `main`, with one subject per commit and green CI |
| Documentation | When a versioned file is added, renamed or removed, the `README` and the documentation in `docs/` are updated in the same pull request |

## 3. Verification

Every change passes these commands before the pull request. The tools run inside the `ghcr.io/insper-riscv/dev_tools:latest` container.

```bash
./fetch.sh && ./build.sh && ./run.sh   # Builds and checks the CRC-32 of the last frame on Spike
```

The run ends with `CRC-32 confere com o gabarito: 67371a4f`. In addition, each changed file passes the verification section of its language guide (`clang-format` and `clang-tidy` for C, `shellcheck` and `shfmt` for Bash, `ruff`, `pyright` and the other tools for Python, and the Markdown checks).

---

Copyright 2026 Insper. Licensed under the [Apache License, Version 2.0](LICENSE).
