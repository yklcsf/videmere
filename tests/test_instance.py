"""A second start hands its files to the open window over a named pipe."""
import os
import queue
import uuid

import pytest

from videmere import instance

pytestmark = pytest.mark.skipif(os.name != "nt", reason="named pipes are Windows only")


def test_paths_reach_the_open_window():
    addr = rf"\\.\pipe\videmere-test-{uuid.uuid4().hex}"
    received = queue.Queue()
    assert instance.listen(received.put, addr) is not None
    assert instance.hand_over(["C:\\Videolar\\Doğum günü.mp4", "D:\\Oyun"], addr)
    assert received.get(timeout=5) == ["C:\\Videolar\\Doğum günü.mp4", "D:\\Oyun"]
    assert instance.hand_over([], addr)
    assert received.get(timeout=5) == []


def test_without_an_open_window_nothing_is_handed_over():
    assert not instance.hand_over(["a.mp4"], rf"\\.\pipe\videmere-test-{uuid.uuid4().hex}")


def test_only_one_window_listens():
    addr = rf"\\.\pipe\videmere-test-{uuid.uuid4().hex}"
    assert instance.listen(lambda paths: None, addr) is not None
    assert instance.listen(lambda paths: None, addr) is None
