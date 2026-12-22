"""One window: a second start, such as from the Send to menu, hands its files to the open window."""
from __future__ import annotations

import json
import os
import threading
from multiprocessing.connection import Client, Listener
from typing import Callable

from . import APP_NAME

# Not a secret: it only keeps unrelated programs from talking to the pipe by accident.
AUTHKEY = APP_NAME.encode()


def address() -> str:
    # Per user, so people signed in to the same computer at once each keep their own window.
    return rf"\\.\pipe\{APP_NAME}-{os.environ.get('USERNAME', 'user')}"


def hand_over(paths: list[str], addr: str | None = None) -> bool:
    """Sends the paths to the open window; False if there is none."""
    try:
        with Client(addr or address(), authkey=AUTHKEY) as conn:
            # JSON rather than pickle, so whatever arrives can never run code.
            conn.send_bytes(json.dumps(list(paths)).encode())
        return True
    except (OSError, EOFError):
        return False


def listen(on_paths: Callable[[list[str]], None], addr: str | None = None) -> Listener | None:
    """Receives paths from later starts; None if another window already listens."""
    try:
        listener = Listener(addr or address(), authkey=AUTHKEY)
    except OSError:
        return None

    def serve() -> None:
        while True:
            try:
                with listener.accept() as conn:
                    paths = json.loads(conn.recv_bytes(1 << 20))
            except Exception:  # a broken or foreign connection must not stop the next start getting through
                continue
            if isinstance(paths, list) and all(isinstance(p, str) for p in paths):
                on_paths(paths)

    threading.Thread(target=serve, daemon=True).start()
    return listener
