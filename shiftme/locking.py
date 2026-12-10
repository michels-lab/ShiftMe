"""OS-backed advisory locks; process exit releases locks, no stale PID guesses."""
from contextlib import contextmanager
from pathlib import Path
import os
import math
import errno
from time import monotonic,sleep

class BusyError(RuntimeError):
    """Another process holds an advisory lock."""

@contextmanager
def exclusive(path,*,timeout=0):
    """Fail immediately by default; workers may request bounded contention wait.

    Never retry unrelated filesystem/permission errors or hold the GUI
    thread waiting for a lock. The caller still rechecks expected state.
    """
    if isinstance(timeout,bool) or not isinstance(timeout,(int,float)) or not math.isfinite(timeout) or not 0<=timeout<=10:
        raise ValueError("Invalid profile lock timeout")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        if os.fstat(handle.fileno()).st_size == 0:
            handle.write(b"\0")
            handle.flush()
        deadline=monotonic()+timeout
        while True:
            handle.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                remaining=deadline-monotonic()
                contention=exc.errno in (errno.EACCES,errno.EAGAIN,errno.EWOULDBLOCK,errno.EDEADLK)
                if not contention:
                    raise
                if remaining<=0:
                    raise BusyError("ShiftMe is busy in another process; retry after it exits.") from exc
                sleep(min(.05,remaining))
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
