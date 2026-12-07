"""Apoio do build.py: ambiente, comandos e arquivos de shell."""

import os
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

SHELL_ASSIGN = re.compile(
    r"^(?:(?:readonly|export)\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$"
)
SHELL_DEFAULT = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]*):-(.*)\}$")
# Código de saída quando o executável não existe, como no sh.
EXIT_NOT_FOUND = 127


class BuildError(Exception):
    """Erro que termina o build com a mensagem no stderr."""


def env(name: str, default: str = "") -> str:
    """Lê uma variável de ambiente, como `${NOME:-padrao}` do shell.

    Parameters
    ----------
    name : str
        Nome da variável.
    default : str, optional
        Valor quando ela não existe ou está vazia, por padrão vazio.

    Returns
    -------
    str
        O valor da variável ou o padrão.
    """
    return os.environ.get(name) or default


def is_on(name: str, default: str = "0") -> bool:
    """Diz se uma variável de ambiente vale 1.

    Parameters
    ----------
    name : str
        Nome da variável.
    default : str, optional
        Valor quando ela não existe ou está vazia, por padrão 0.

    Returns
    -------
    bool
        True se o valor é exatamente 1.
    """
    return env(name, default) == "1"


def run(command: Sequence[str]) -> None:
    """Executa um comando e sai com o código dele se falhar.

    Parameters
    ----------
    command : Sequence[str]
        Comando e argumentos.

    Raises
    ------
    SystemExit
        Se o comando não existir ou terminar com código diferente de 0.
    """
    try:
        code = subprocess.run(command, check=False).returncode
    except FileNotFoundError:
        print(f"{command[0]}: not found", file=sys.stderr, flush=True)
        raise SystemExit(EXIT_NOT_FOUND) from None
    if code != 0:
        raise SystemExit(code)


def parse_shell_vars(path: Path) -> dict[str, str]:
    """Lê as atribuições `NOME=valor` de um arquivo de shell.

    Aceita `readonly` e `export` antes do nome e a forma
    `${NOME:-padrao}`, que vale a variável de ambiente se ela existir.

    Parameters
    ----------
    path : Path
        Arquivo de shell só com atribuições.

    Returns
    -------
    dict[str, str]
        Os valores lidos, por nome.
    """
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = SHELL_ASSIGN.match(line.strip())
        if match is None:
            continue
        value = match[2].strip().strip("\"'")
        default = SHELL_DEFAULT.match(value)
        if default is not None:
            value = env(default[1], default[2])
        values[match[1]] = value
    return values
