# DOOM no Insper-RISC-V

🌐 [Português](README.md) · [English](README.en.md)

Porta do DOOM para o processador RV32IM do [Insper-RISC-V](https://github.com/insper-riscv/Insper-RISC-V), na placa DE0-CV, com vídeo VGA e teclado PS/2.

O jogo usa arquivos de dados chamados WAD e também roda no Spike, o simulador de referência RISC-V, sem placa.

## 1. O que há no repositório

### 1.1. Código

| Item | Conteúdo |
| :--- | :--- |
| `port/` | Liga o jogo à placa, com vídeo, teclado, cartão microSD e menu de escolha |
| `patches/` | Ganhos de desempenho sobre a `doomgeneric`, o motor portável do DOOM |
| `platform_doom/` | Cópia do código de base da plataforma `doom` do Insper-RISC-V |

### 1.2. Scripts

| Item | Conteúdo |
| :--- | :--- |
| `fetch.py` | Baixa o motor, a biblioteca FatFs, o código da plataforma e a WAD shareware |
| `build.py` | Compila a porta dentro do container `dev_tools` |
| `run.sh` | Roda uma demonstração no Spike e confere o último quadro |
| `scripts/` | Imagem e gravação da placa, testes, medições e estudo de caches |

## 2. Como usar e testar

Você precisa de `git`, `curl`, `uv` e `docker`.

### 2.1. No Spike, sem placa

```bash
uv run fetch.py && uv run build.py && ./run.sh
```

A execução termina com `CRC-32 confere com o gabarito: 67371a4f`.

### 2.2. Para a placa

Depois do `fetch.py`, este comando monta o jogo que lê as WADs de um cartão FAT32:

```bash
PLATFORM_DIR=platform_doom SDFS=fatfs MENU=1 VIDEO=1 INTERACTIVE=1 SD=demand ONDEMAND=1 uv run scripts/image.py
```

Para gravar a placa, siga o [guia de instalação](docs/pt-br/INSTALAR.md). Ele substitui os comandos de carga que o script imprime.

## 3. Por onde começar

| Quero | Leia |
| :--- | :--- |
| Instalar o jogo na placa | [Instalar na DE0-CV](docs/pt-br/INSTALAR.md) |
| Compilar e rodar no Spike | [Build e execução](docs/pt-br/BUILD.md) |
| Escolher os jogos e preparar o cartão | [Modos do cartão microSD](docs/pt-br/MODOS-DO-CARTAO.md) |
| Saber as teclas | [Teclas](docs/pt-br/TECLAS.md) |
| Ver todos os documentos | [Índice da documentação](docs/pt-br/README.md) |

Para contribuir, veja o [guia de contribuição](CONTRIBUTING.md).

## 4. Licença

| Parte | Licença |
| :--- | :--- |
| Código escrito para este repositório | [Apache 2.0](LICENSE) |
| Motor `doomgeneric` e os arquivos de `patches/` | GPL, versão 2 ou posterior |
| FatFs, do autor ChaN | Licença permissiva própria, que pede manter o aviso de copyright |
| `doom1.wad` shareware | Licença própria, que só permite redistribuir o pacote original sem modificação |

O motor, o FatFs e as WADs não são versionados aqui. O `fetch.py` baixa o que for preciso.

O programa compilado liga o motor GPL ao código deste repositório. Quem o distribuir precisa cumprir a GPL do motor, incluindo o texto da licença e o código-fonte correspondente.

---

Copyright 2026 Insper. Licenciado sob a [Apache License, Version 2.0](LICENSE).
