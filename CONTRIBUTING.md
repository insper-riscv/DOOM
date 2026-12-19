# Guia de Contribuição

🌐 [Português](CONTRIBUTING.md) · [English](CONTRIBUTING.en.md)

Este documento define as regras de contribuição ao repositório `DOOM`, a porta do DOOM para o processador do projeto Insper-RISC-V. As regras de código por linguagem são as dos [guias de contribuição da organização](https://github.com/insper-riscv/.github/tree/main/contributing/pt-br), e este documento acrescenta o que é só deste repositório.

## 1. Guias por Linguagem

O repositório contém código nas linguagens abaixo, e cada uma segue o guia correspondente.

| Linguagem | Onde aparece | Guia |
| :--- | :--- | :--- |
| C | `port/`, `platform_doom/runtime/`, `scripts/` | [c.md](https://github.com/insper-riscv/.github/blob/main/contributing/pt-br/c.md) |
| Bash | `run.sh`, `scripts/*.sh` e `scripts/vp_test/build.sh` | [bash.md](https://github.com/insper-riscv/.github/blob/main/contributing/pt-br/bash.md) |
| Python | `build.py`, `fetch.py`, `scripts/*.py` e subpastas | [python.md](https://github.com/insper-riscv/.github/blob/main/contributing/pt-br/python.md) |
| Markdown | `README`, `CONTRIBUTING` e `docs/` | [markdown.md](https://github.com/insper-riscv/.github/blob/main/contributing/pt-br/markdown.md) |

As regras comuns da organização valem em todo o repositório.

| Regra | Especificação |
| :--- | :--- |
| Idioma | Identificadores em inglês; comentários e documentação em português, com versão em inglês espelhada nos `README` e `CONTRIBUTING` |
| Supressões | Etiquetas que silenciam uma ferramenta (`noqa`, `type: ignore`, `nosec`, `NOLINT`, `shellcheck disable`) são proibidas; a causa raiz é corrigida |
| Segredos | Nunca no código, em `.env` versionado ou na linha de comando |
| Python | Sempre `uv` (`uv run`, `uvx`); `python`, `python3` e `pip` diretos são proibidos |

## 2. Regras do Repositório

| Regra | Especificação |
| :--- | :--- |
| Código de terceiros | A `doomgeneric` e o WAD são baixados pelo `fetch.py` e nunca versionados; alterações na `doomgeneric` entram como arquivos `.patch` em `patches/` |
| Licença | O código do repositório é Apache 2.0; o binário que junta o jogo e a camada de plataforma é GPL-2.0 |
| Comportamento | Um pull request de estilo, nomes ou documentação não muda o comportamento; o jogo continua compilando e rodando no teste da seção 3 |
| Pull request | Aberto contra a `main`, com um assunto por commit e o CI verde |
| Documentação | Ao adicionar, renomear ou remover um arquivo versionado, o `README` e a documentação em `docs/` são atualizados no mesmo pull request |

## 3. Verificação

Toda alteração passa por estes comandos antes do pull request. As ferramentas rodam dentro do container `ghcr.io/insper-riscv/dev_tools:latest`.

```bash
uv run fetch.py && uv run build.py && ./run.sh   # Compila e confere o CRC-32 do último quadro no Spike
```

A execução termina com `CRC-32 confere com o gabarito: 67371a4f`. Além disso, cada arquivo alterado passa pela seção de verificação do guia da sua linguagem (`clang-format` e `clang-tidy` para C, `shellcheck` e `shfmt` para Bash, `ruff`, `pyright` e as demais ferramentas para Python, e as conferências de Markdown).

O CI roda os checks `Python: Lint`, `C: Lint`, `Shell: Lint` e `Markdown: Lint` (os guias da organização por linguagem), `DOOM: Spike-Layout` (a execução acima), `CI: Reuse` (reaproveita o resultado de um passe anterior das mesmas entradas) e `Repository: Version-Bump` (um pull request que muda código sobe a versão do `pyproject.toml` e do `uv.lock`). O job `Python: Lint` também roda o `riscv-tools --root . check-names`, que recusa nomes antigos.

---

Copyright 2026 Insper. Licenciado sob a [Apache License, Version 2.0](LICENSE).
