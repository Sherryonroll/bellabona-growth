"""Single local inference slot across the console and worker on Windows."""
import asyncio
import os
from contextlib import contextmanager, asynccontextmanager

from .core import ROOT


@contextmanager
def lock(name):
    folder = ROOT.parent / "private"
    folder.mkdir(exist_ok=True)
    with (folder / (name+".lock")).open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
        else:
            yield True  # closing the file also releases the lock on crash


@asynccontextmanager
async def priority():
    with lock("interactive"):
        while True:
            with lock("inference") as acquired:
                if acquired:
                    yield
                    return
            await asyncio.sleep(.075)
