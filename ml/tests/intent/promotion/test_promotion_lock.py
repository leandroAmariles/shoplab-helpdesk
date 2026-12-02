"""Only one promotion at a time from the same working copy (LAB-119)."""

from pathlib import Path

import pytest

from intent.errors import PromotionLockedError
from intent.promotion.lock import promotion_lock


def test_a_second_lock_is_refused_and_names_the_file(tmp_path: Path) -> None:
    path = tmp_path / "sub" / ".promotion.lock"

    with promotion_lock(path):
        with pytest.raises(PromotionLockedError) as refused:
            with promotion_lock(path):
                pytest.fail("the second lock must not be acquired")
        assert str(path) in str(refused.value)
        assert path.exists()


def test_the_lock_is_released_on_exit_and_on_error(tmp_path: Path) -> None:
    path = tmp_path / ".promotion.lock"

    with promotion_lock(path):
        pass
    assert not path.exists()

    with pytest.raises(RuntimeError):
        with promotion_lock(path):
            raise RuntimeError("boom")
    assert not path.exists()
