"""Stub mínimo do cocotb: só o que os scripts do DOOM usam."""

from collections.abc import Callable, Coroutine
from typing import Any

def test[F: Callable[..., Coroutine[Any, Any, None]]]() -> Callable[
    [F], F
]: ...
def start_soon(coro: Coroutine[Any, Any, None]) -> object: ...
