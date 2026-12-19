"""Modo de uso do build (MODE) e a memória de instruções do Spike.

O modo single usa uma só WAD; o modo sd lê todas do cartão com o menu.
"""

import os

from scripts.buildenv import BuildError, env

# A memória de instruções do Spike (região rom do link.ld) guarda o
# código e a WAD:
# 5 MiB menos 4 KiB, no lugar dos 4 MiB do padrão do link.ld.
SPIKE_ROM_LENGTH = "0x4FF000"
MODES = ("single", "sd")
# Variáveis que o modo sd liga quando o usuário não as define.
SD_MODE_DEFAULTS = {
    "TARGET": "board",
    "MENU": "1",
    "VIDEO": "1",
    "INTERACTIVE": "1",
    "SD": "demand",
    "ONDEMAND": "1",
}
# Variáveis do cartão e do menu, que o modo single explícito recusa.
SD_VARIABLES = ("MENU", "SD", "SDFS", "ONDEMAND", "MENU_AUTO", "MENU_SCRIPT")


def apply_mode() -> None:
    """Aplica o modo de uso (MODE) como padrões das outras variáveis.

    O modo single (padrão) usa uma só WAD, a doom1.wad shareware, sem
    menu nem cartão. O modo sd liga o menu, o vídeo, o teclado e a
    leitura das WADs no cartão (alvo board), sem sobrescrever o que o
    usuário definiu.

    Raises
    ------
    BuildError
        Se o modo for inválido, ou se o modo single, pedido de forma
        explícita, vier com variáveis do cartão ou do menu.
    """
    mode = env("MODE", "single")
    if mode not in MODES:
        raise BuildError(f"MODE invalido: {mode} (single ou sd)")
    if mode == "single":
        used = [name for name in SD_VARIABLES if os.environ.get(name)]
        if "MODE" in os.environ and used:
            raise BuildError(
                f"MODE=single usa uma WAD so e nao combina com {used[0]}"
            )
        return
    for name, value in SD_MODE_DEFAULTS.items():
        os.environ.setdefault(name, value)


def spike_rom_args(target: str) -> list[str]:
    """Devolve o argumento de link que amplia a memória de instruções.

    Vale só para o Spike.

    Parameters
    ----------
    target : str
        Alvo do build.

    Returns
    -------
    list[str]
        O ``--defsym`` de INSTR_LENGTH no alvo spike, e nada nos demais.
    """
    if target != "spike":
        return []
    return [f"-Wl,--defsym=INSTR_LENGTH={SPIKE_ROM_LENGTH}"]
