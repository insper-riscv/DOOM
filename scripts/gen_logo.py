#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Gera port/doom_logo_data.h: a palavra INSPER ao estilo do DOOM.

Letras pesadas em vermelho sangue, com gotas escorrendo.

Uso (só biblioteca padrão mais Pillow, rodado por uv):

    uv run --no-project --with pillow scripts/gen_logo.py [--png p.png]

O bitmap tem 5 valores por pixel: 0 transparente, 1 contorno escuro,
2 sangue escuro, 3 sangue, 4 brilho. O desenho em tempo de execução
(port/doom_logo.c) troca cada valor pela entrada da paleta do jogo mais
próxima da cor. A semente fixa das gotas faz a saída ser sempre a mesma.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

TEXT = "INSPER"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SIZE = 19
SEED = 1993

# Largura máxima de uma linha do cabeçalho gerado, como no clang-format.
MAX_COLUMNS = 80

# Limiar de luminosidade a partir do qual o pixel pertence à letra.
THRESHOLD = 110
# Probabilidade de uma coluna elegível gerar uma gota.
DRIP_PROBABILITY = 0.32
# Margem lateral, em colunas, onde não nascem gotas.
DRIP_MARGIN = 3
# Folga, em linhas, acima da base do texto onde a gota ainda nasce.
DRIP_SLACK = 2
# Menor e maior comprimento de uma gota, em pixels.
DRIP_MIN_LENGTH = 3
DRIP_MAX_LENGTH = 7
# Largura de uma gota, em pixels.
DRIP_WIDTH = 2
# Colunas puladas após uma gota para a próxima não encostar nela.
DRIP_SKIP = 6
# Linhas do fundo da letra que recebem o sangue escuro.
DARK_ROWS = 4

# Fator de ampliação da prévia em PNG.
PREVIEW_SCALE = 6

# Valores do bitmap.
CLEAR = 0
OUTLINE = 1
BLOOD_DARK = 2
BLOOD = 3
GLOSS = 4

# Constantes do gerador Mersenne Twister (MT19937).
MT_SIZE = 624
MT_SHIFT = 397
MT_WORD_MASK = 0xFFFFFFFF
MT_UPPER_MASK = 0x80000000
MT_LOWER_MASK = 0x7FFFFFFF
MT_MATRIX = 0x9908B0DF
MT_INIT_SEED = 19650218
MT_INIT_MULT = 1812433253
MT_KEY_MULT_A = 1664525
MT_KEY_MULT_B = 1566083941
MT_TEMPER_B = 0x9D2C5680
MT_TEMPER_C = 0xEFC60000
FLOAT_HIGH_BITS = 5
FLOAT_LOW_BITS = 6
FLOAT_SCALE = 67108864.0
FLOAT_NORM = 1.0 / 9007199254740992.0
WORD_BITS = 32


class DeterministicRandom:
    """Gerador Mersenne Twister com a sequência do `random.Random`.

    As gotas do logo precisam repetir a mesma sequência a cada
    execução, byte a byte, e não têm função criptográfica. Por isso o
    MT19937 é reimplementado aqui com o mesmo algoritmo de semeadura e
    de sorteio do módulo `random`, sem depender de um gerador que a
    análise de segurança reserva a outro uso.

    Parameters
    ----------
    seed : int
        Semente inteira não negativa.
    """

    def __init__(self, seed: int) -> None:
        """Semeia o gerador."""
        self._state = self._seed_state([seed])
        self._index = MT_SIZE

    @staticmethod
    def _seed_state(key: list[int]) -> list[int]:
        """Espalha a chave de semeadura sobre o estado de 624 palavras.

        Parameters
        ----------
        key : list[int]
            Palavras de 32 bits da semente.

        Returns
        -------
        list[int]
            Estado inicial do gerador.
        """
        state = [MT_INIT_SEED]
        for i in range(1, MT_SIZE):
            prev = state[i - 1]
            state.append(
                (MT_INIT_MULT * (prev ^ (prev >> 30)) + i) & MT_WORD_MASK
            )
        i, j = 1, 0
        for _ in range(max(MT_SIZE, len(key))):
            prev = state[i - 1]
            state[i] = (
                (state[i] ^ ((prev ^ (prev >> 30)) * MT_KEY_MULT_A))
                + key[j]
                + j
            ) & MT_WORD_MASK
            i, j = i + 1, (j + 1) % len(key)
            if i >= MT_SIZE:
                state[0] = state[MT_SIZE - 1]
                i = 1
        for _ in range(MT_SIZE - 1):
            prev = state[i - 1]
            state[i] = (
                (state[i] ^ ((prev ^ (prev >> 30)) * MT_KEY_MULT_B)) - i
            ) & MT_WORD_MASK
            i += 1
            if i >= MT_SIZE:
                state[0] = state[MT_SIZE - 1]
                i = 1
        state[0] = MT_UPPER_MASK
        return state

    def _twist(self) -> None:
        """Regenera as 624 palavras do estado."""
        state = self._state
        for k in range(MT_SIZE):
            y = (state[k] & MT_UPPER_MASK) | (
                state[(k + 1) % MT_SIZE] & MT_LOWER_MASK
            )
            state[k] = (
                state[(k + MT_SHIFT) % MT_SIZE]
                ^ (y >> 1)
                ^ (MT_MATRIX if y & 1 else 0)
            )
        self._index = 0

    def _next_word(self) -> int:
        """Sorteia a próxima palavra de 32 bits.

        Returns
        -------
        int
            Palavra temperada.
        """
        if self._index >= MT_SIZE:
            self._twist()
        word = self._state[self._index]
        self._index += 1
        word ^= word >> 11
        word ^= (word << 7) & MT_TEMPER_B
        word ^= (word << 15) & MT_TEMPER_C
        word ^= word >> 18
        return word & MT_WORD_MASK

    def random(self) -> float:
        """Sorteia um número em [0, 1) com 53 bits de precisão.

        Returns
        -------
        float
            Número sorteado.
        """
        high = self._next_word() >> FLOAT_HIGH_BITS
        low = self._next_word() >> FLOAT_LOW_BITS
        return (high * FLOAT_SCALE + low) * FLOAT_NORM

    def randint(self, low: int, high: int) -> int:
        """Sorteia um inteiro em [low, high], como o `random.randint`.

        Parameters
        ----------
        low : int
            Menor valor possível.
        high : int
            Maior valor possível.

        Returns
        -------
        int
            Inteiro sorteado.
        """
        span = high - low + 1
        bits = span.bit_length()
        value = self._next_word() >> (WORD_BITS - bits)
        while value >= span:
            value = self._next_word() >> (WORD_BITS - bits)
        return low + value


def _letter_mask() -> list[list[int]]:
    """Desenha o texto e o binariza.

    Returns
    -------
    list[list[int]]
        Máscara com 1 onde há letra, indexada por linha e coluna.
    """
    font = ImageFont.truetype(FONT, SIZE)
    left, top, right, bottom = font.getbbox(TEXT)
    w, h = int(right - left) + 4, int(bottom - top) + 14
    img = Image.new("L", (w, h), 0)
    ImageDraw.Draw(img).text((2 - left, 2 - top), TEXT, font=font, fill=255)
    pixels = img.tobytes()
    return [
        [1 if pixels[y * w + x] > THRESHOLD else 0 for x in range(w)]
        for y in range(h)
    ]


def _draw_drip(mask: list[list[int]], x: int, y0: int, length: int) -> None:
    """Desenha uma gota de largura fixa com a ponta redonda.

    Parameters
    ----------
    mask : list[list[int]]
        Máscara da letra, alterada no lugar.
    x : int
        Coluna da borda esquerda da gota.
    y0 : int
        Última linha da letra nessa coluna.
    length : int
        Comprimento da gota, em pixels.
    """
    h, w = len(mask), len(mask[0])
    for dx in range(DRIP_WIDTH):
        for dy in range(1, length + 1):
            if y0 + dy < h and x + dx < w:
                mask[y0 + dy][x + dx] = 1
    if y0 + length + 1 < h:  # Gota redonda no fim.
        for dx in range(DRIP_WIDTH):
            mask[y0 + length + 1][x + dx] = 1


def _try_drip(
    mask: list[list[int]],
    x: int,
    body_bottom: int,
    rng: DeterministicRandom,
) -> bool:
    """Tenta fazer uma gota escorrer da coluna x.

    Parameters
    ----------
    mask : list[list[int]]
        Máscara da letra, alterada no lugar quando a gota nasce.
    x : int
        Coluna candidata.
    body_bottom : int
        Última linha com pixel de letra.
    rng : DeterministicRandom
        Gerador das gotas.

    Returns
    -------
    bool
        Verdadeiro quando a gota foi desenhada.
    """
    col = [y for y in range(len(mask)) if mask[y][x]]
    if not col or rng.random() >= DRIP_PROBABILITY:
        return False
    y0 = max(col)
    if y0 < body_bottom - DRIP_SLACK:
        return False
    _draw_drip(mask, x, y0, rng.randint(DRIP_MIN_LENGTH, DRIP_MAX_LENGTH))
    return True


def _add_drips(mask: list[list[int]], body_bottom: int) -> None:
    """Acrescenta gotas em colunas escolhidas, com tamanhos diferentes.

    Parameters
    ----------
    mask : list[list[int]]
        Máscara da letra, alterada no lugar.
    body_bottom : int
        Última linha com pixel de letra.
    """
    w = len(mask[0])
    rng = DeterministicRandom(SEED)
    x = DRIP_MARGIN
    while x < w - DRIP_MARGIN:
        x += DRIP_SKIP if _try_drip(mask, x, body_bottom, rng) else 1


def _shade_pixel(mask: list[list[int]], x: int, y: int, bottom: int) -> int:
    """Escolhe o valor de um pixel: brilho no topo, sangue embaixo.

    Parameters
    ----------
    mask : list[list[int]]
        Máscara da letra com as gotas.
    x : int
        Coluna do pixel.
    y : int
        Linha do pixel.
    bottom : int
        Última linha com pixel de letra.

    Returns
    -------
    int
        Valor do bitmap, sem o contorno.
    """
    if not mask[y][x]:
        return CLEAR
    if y == 0 or not mask[y - 1][x]:
        return GLOSS
    return BLOOD_DARK if y > bottom - DARK_ROWS else BLOOD


def _touches_letter(mask: list[list[int]], x: int, y: int) -> bool:
    """Diz se o pixel encosta na letra por cima ou pela esquerda.

    Parameters
    ----------
    mask : list[list[int]]
        Máscara da letra com as gotas.
    x : int
        Coluna do pixel.
    y : int
        Linha do pixel.

    Returns
    -------
    bool
        Verdadeiro se o vizinho de cima ou da esquerda é letra.
    """
    above = y > 0 and bool(mask[y - 1][x])
    left = x > 0 and bool(mask[y][x - 1])
    return above or left


def render() -> list[list[int]]:
    """Desenha o logo com as gotas.

    Returns
    -------
    list[list[int]]
        Bitmap com 5 valores por pixel, indexado por linha e coluna.
    """
    mask = _letter_mask()
    body_bottom = max(y for y, row in enumerate(mask) if any(row))
    _add_drips(mask, body_bottom)
    return [
        [
            _shade_pixel(mask, x, y, body_bottom)
            or (OUTLINE if _touches_letter(mask, x, y) else CLEAR)
            for x in range(len(mask[0]))
        ]
        for y in range(len(mask))
    ]


def _pack_values(values: list[int]) -> list[str]:
    """Reparte os valores em linhas de até 80 colunas.

    Parameters
    ----------
    values : list[int]
        Valores do bitmap, linha a linha.

    Returns
    -------
    list[str]
        Linhas do inicializador, com 4 espaços de indentação.
    """
    lines: list[str] = []
    current = "   "
    for value in values:
        token = f"{value},"
        if len(current) + 1 + len(token) > MAX_COLUMNS:
            lines.append(current)
            current = "   "
        current += " " + token
    lines.append(current)
    return lines


def write_header(bm: list[list[int]], path: Path) -> None:
    """Grava o bitmap como cabeçalho C.

    Parameters
    ----------
    bm : list[list[int]]
        Bitmap do logo.
    path : Path
        Arquivo de saída.
    """
    h, w = len(bm), len(bm[0])
    lines = [
        "/* Gerado por scripts/gen_logo.py: nao edite. */",
        "#ifndef DOOM_LOGO_DATA_GUARD",
        "#define DOOM_LOGO_DATA_GUARD",
        "#include <stdint.h>",
        "/* Largura do logo, em pixels. */",
        f"#define DOOM_LOGO_PX_W {w}",
        "/* Altura do logo, em pixels. */",
        f"#define DOOM_LOGO_PX_H {h}",
        "/* Pixels do logo: 0 transparente, 1 contorno escuro, */",
        "/* 2 sangue escuro, 3 sangue, 4 brilho. */",
        "static const uint8_t "
        "kDoomLogoBits[DOOM_LOGO_PX_W * DOOM_LOGO_PX_H] = {",
    ]
    lines.extend(_pack_values([v for row in bm for v in row]))
    lines += ["};", "#endif", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_png(bm: list[list[int]], path: Path) -> None:
    """Grava uma prévia ampliada seis vezes do bitmap.

    Parameters
    ----------
    bm : list[list[int]]
        Bitmap do logo.
    path : Path
        Arquivo PNG de saída.
    """
    pal = {
        0: (40, 40, 40),
        1: (20, 0, 0),
        2: (110, 0, 0),
        3: (190, 10, 10),
        4: (255, 70, 40),
    }
    h, w = len(bm), len(bm[0])
    img = Image.new("RGB", (w * PREVIEW_SCALE, h * PREVIEW_SCALE))
    draw = ImageDraw.Draw(img)
    for y in range(h):
        for x in range(w):
            left, top = x * PREVIEW_SCALE, y * PREVIEW_SCALE
            draw.rectangle(
                (
                    left,
                    top,
                    left + PREVIEW_SCALE - 1,
                    top + PREVIEW_SCALE - 1,
                ),
                fill=pal[bm[y][x]],
            )
    img.save(path)


def main() -> None:
    """Gera o cabeçalho e, se pedido, a prévia em PNG."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--png", type=Path)
    ap.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent.parent
        / "port"
        / "doom_logo_data.h",
    )
    args = ap.parse_args()
    bm = render()
    write_header(bm, args.out)
    if args.png:
        write_png(bm, args.png)
    print(f"{len(bm[0])}x{len(bm)} em {args.out}")


if __name__ == "__main__":
    main()
