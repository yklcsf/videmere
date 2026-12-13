"""Windows integration: file times, sleep prevention, app data, log and shortcuts."""
from __future__ import annotations

import ctypes
import datetime
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from . import APP_NAME

WINDOWS = os.name == "nt"
CREATE_NO_WINDOW = 0x08000000 if WINDOWS else 0
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000 if WINDOWS else 0

CSIDL_SENDTO = 0x09
CSIDL_DESKTOP = 0x10
FR_PRIVATE = 0x10


def base_dir() -> Path:
    """Folder of the bundled files: PyInstaller's _MEIPASS, or the project root in development."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def data_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / APP_NAME


def log_file() -> Path:
    return data_dir() / "errors.log"


def write_log(title: str, text: str) -> None:
    try:
        data_dir().mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(log_file(), "a", encoding="utf-8") as f:
            f.write(f"--- {stamp} {title}\n{text.strip()}\n\n")
    except OSError:
        pass


def load_settings() -> dict:
    try:
        return json.loads((data_dir() / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(settings: dict) -> None:
    try:
        data_dir().mkdir(parents=True, exist_ok=True)
        (data_dir() / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    except OSError:
        pass


def copy_times(src: Path, dst: Path) -> None:
    """Copies the modified time, and on Windows the created time, from src to dst."""
    st = src.stat()
    os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))
    if not WINDOWS:
        return
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                     wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    file_write_attributes, open_existing, file_attribute_normal = 0x100, 3, 0x80
    handle = kernel32.CreateFileW(str(dst), file_write_attributes, 0, None, open_existing,
                                  file_attribute_normal, None)
    if handle == ctypes.c_void_p(-1).value:
        return
    try:
        filetime = st.st_birthtime_ns // 100 + 116444736000000000
        created = wintypes.FILETIME(filetime & 0xFFFFFFFF, filetime >> 32)
        kernel32.SetFileTime(handle, ctypes.byref(created), None, None)
    finally:
        kernel32.CloseHandle(handle)


def keep_awake(on: bool) -> None:
    """Keeps the computer from sleeping while the calling thread works."""
    if WINDOWS:
        es_continuous, es_system_required = 0x80000000, 0x1
        ctypes.windll.kernel32.SetThreadExecutionState(es_continuous | (es_system_required if on else 0))


def load_font(path: Path) -> bool:
    """Makes a font file usable by this process only, without installing it."""
    return WINDOWS and path.exists() and ctypes.windll.gdi32.AddFontResourceExW(str(path), FR_PRIVATE, 0) > 0


def shortcut_path(csidl: int) -> Path | None:
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) != 0:
        return None
    return Path(buf.value) / f"{APP_NAME}.lnk"


def write_shortcut(lnk: Path) -> bool:
    if getattr(sys, "frozen", False):
        target, args, workdir = sys.executable, "", str(Path(sys.executable).parent)
        icon = f"{sys.executable},0"
    else:
        target = str(Path(sys.executable).with_name("pythonw.exe"))
        args, workdir, icon = f"-m {__package__}", str(base_dir()), ""
    # Paths go through environment variables so quotes and non-ASCII names need no escaping.
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK);"
              "$s.TargetPath=$env:TARGET;$s.Arguments=$env:ARGS;$s.WorkingDirectory=$env:DIR;"
              "if($env:ICON){$s.IconLocation=$env:ICON};$s.Save()")
    env = dict(os.environ, LNK=str(lnk), TARGET=target, ARGS=args, DIR=workdir, ICON=icon)
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                            env=env, capture_output=True, creationflags=CREATE_NO_WINDOW)
    return result.returncode == 0 and lnk.exists()
