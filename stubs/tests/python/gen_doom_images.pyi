"""Stub mínimo do gerador das imagens do DOOM do Insper-RISC-V."""

WORD: int
LAUNCH_OFFSET: int
LAUNCH_MAGIC: int

def build() -> dict[str, str]: ...
def words_of(data: bytes) -> list[int]: ...
