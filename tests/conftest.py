from pathlib import Path

import pytest

from videmere import system


@pytest.fixture(autouse=True)
def data_dir(monkeypatch, tmp_path) -> Path:
    """Keeps tests away from the real log and settings."""
    folder = tmp_path / "data"
    monkeypatch.setattr(system, "data_dir", lambda: folder)
    return folder


def touch(path: Path, size: int = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path
