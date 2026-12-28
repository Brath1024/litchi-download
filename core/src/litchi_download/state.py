"""Private per-user state directory helpers for session tokens and local queues."""

from __future__ import annotations

import os
import secrets
import stat
import tempfile
from pathlib import Path

STATE_DIR_ENV = "LITCHI_DOWNLOAD_STATE_DIR"

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


class StateError(RuntimeError):
    def __init__(self, message: str, code: str = "invalid_state_dir"):
        super().__init__(message)
        self.code = code


def _uid() -> int | None:
    getuid = getattr(os, "getuid", None)
    return getuid() if getuid is not None else None


def _verify_owner(info: os.stat_result, label: str) -> None:
    uid = _uid()
    if uid is not None and info.st_uid != uid:
        raise StateError(f"{label} is not owned by the current user")


def _validate_dir(path: Path) -> None:
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise StateError(f"state directory is not accessible: {path}") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise StateError("state directory must be a real directory, not a symlink")
    _verify_owner(info, "state directory")
    try:
        os.chmod(path, 0o700)
    except OSError as exc:
        raise StateError(
            f"could not restrict state directory permissions: {exc}"
        ) from exc
    if os.name == "posix":
        restricted = os.lstat(path)
        if stat.S_IMODE(restricted.st_mode) & 0o077:
            raise StateError("state directory permissions are too open")


def state_dir() -> Path:
    raw = os.environ.get(STATE_DIR_ENV)
    if raw:
        if "\x00" in raw:
            raise StateError("state directory path is invalid")
        path = Path(raw).expanduser()
        if not path.is_absolute():
            raise StateError("state directory path must be absolute")
    else:
        path = Path(tempfile.gettempdir()) / f"litchi-download-{os.getuid()}"
    try:
        os.mkdir(path, 0o700)
    except FileExistsError:
        pass
    except OSError as exc:
        raise StateError(f"could not create state directory: {exc}") from exc
    _validate_dir(path)
    return path


def read_private_text(path: Path) -> str:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise OSError("state file must be a regular file")
        _verify_owner(info, "state file")
        raw_fd = fd
        fd = -1
        with os.fdopen(raw_fd, "r", encoding="utf-8") as fh:
            return fh.read()
    finally:
        if fd >= 0:
            os.close(fd)


def atomic_write_private(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(tmp, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fd = -1
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if fd >= 0:
            os.close(fd)
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def lock_exclusive(path: Path):
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise StateError("lock file must be a regular file")
        _verify_owner(info, "lock file")
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            elif msvcrt is not None:  # pragma: no cover - Windows
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:  # pragma: no cover
                raise StateError("file locking is unavailable on this platform")
        except OSError as exc:
            raise StateError(
                "another AIHOT push is already using the local queue",
                code="queue_busy",
            ) from exc
    except Exception:
        os.close(fd)
        raise
    return fd


def unlock(fd: int) -> None:
    try:
        if fcntl is not None:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
        elif msvcrt is not None:  # pragma: no cover - Windows
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
    finally:
        os.close(fd)
