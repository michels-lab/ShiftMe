"""OS-backed locks with bounded in-process arbitration of profile transactions."""
from contextlib import contextmanager
from pathlib import Path
from threading import Condition, get_ident
from time import monotonic
import os

class BusyError(RuntimeError):
    """Another operation holds an advisory lock."""


# A profile now has concurrent foreground and snapshot workers. The OS lock
# remains authoritative across processes. Serialize only these in-process
# transactions; other lock types and external contention remain nonblocking.
_PROFILE_WAIT_SECONDS = 5.0
_profile_condition = Condition()
_profile_owners = {}


@contextmanager
def _profile_lane(path):
    if path.name != "settings.lock":
        yield
        return
    key = os.path.normcase(str(path.resolve()))
    owner = get_ident()
    deadline = monotonic() + _PROFILE_WAIT_SECONDS
    with _profile_condition:
        while key in _profile_owners:
            if _profile_owners[key] == owner:
                raise BusyError("ShiftMe profile transaction is not reentrant.")
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise BusyError("ShiftMe profile transaction is busy; retry shortly.")
            _profile_condition.wait(remaining)
        _profile_owners[key] = owner
    try:
        yield
    finally:
        with _profile_condition:
            del _profile_owners[key]
            _profile_condition.notify_all()


@contextmanager
def exclusive(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _profile_lane(path):
        with path.open("a+b") as handle:
            if os.fstat(handle.fileno()).st_size == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise BusyError("ShiftMe is busy in another process; retry after it exits.") from exc
            try:
                yield
            finally:
                handle.seek(0)
                if os.name == "nt":
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
