import shutil
from pathlib import Path

import pytest

from rockagent.store import Store

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def store(tmp_path):
    """An empty registry with a private copy of the real capability catalog."""
    shutil.copytree(REPO / "catalog", tmp_path / "catalog")
    return Store(tmp_path)
