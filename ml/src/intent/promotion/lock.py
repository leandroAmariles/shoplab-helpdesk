"""Lock file around read-decide-move of the champion alias (LAB-119): MLflow has no compare-and-swap.

It only protects promotions started from the same working copy.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from intent.errors import PromotionLockedError


@contextmanager
def promotion_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise PromotionLockedError(
            f"Hay otra promoción en curso (bloqueo: {path}). Si quedó abandonado tras una interrupción, "
            "borra ese archivo y vuelve a intentarlo."
        ) from exc
    os.close(descriptor)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)
