"""Stops the streaming client (SIGSTOP) while a Steam menu covers it, sharing that job with Input Extender.

A signal does not say who stopped a process, so one side's SIGCONT would undo the other's stop. Each side therefore
keeps a marker file holding its own PID, changes it only under a shared lock, and resumes the stream only when the
other side's marker does not name a living process. Nothing is polled."""
from __future__ import annotations

import fcntl
import logging
import os
import signal
from contextlib import contextmanager
from typing import Callable, Iterator, List, Optional

from .paths import Paths

OWN_MARKER = "stream-freeze"
OTHER_MARKER = "hix-freeze"  # Input Extender's: only ever read
LOCK = "stream-freeze.lock"
CLIENT_NAMES = (b"streaming_client", b"streaming_client.real")


class Freezer:
    def __init__(self, paths: Paths, logger: logging.Logger, send: Callable[[int, int], None] = os.kill):
        self.paths = paths
        self.log = logger
        self.send = send
        self.appid: Optional[str] = None
        self.frozen = False

    def _path(self, name: str) -> str:
        return os.path.join(self.paths.runtime_dir, name)

    @contextmanager
    def _locked(self) -> Iterator[None]:
        # Read only, so that root and the user can both open it.
        handle = os.open(self._path(LOCK), os.O_RDONLY | os.O_CREAT, 0o644)
        try:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield
        finally:
            os.close(handle)

    def _targets(self, appid: Optional[str]) -> List[int]:
        """The streaming client of the game `appid`, or of any game when it is not known."""
        found = []
        try:
            entries = os.listdir(self.paths.proc_root)
        except OSError:
            return found
        for entry in entries:
            if not entry.isdigit():
                continue
            try:
                with open(os.path.join(self.paths.proc_root, entry, "cmdline"), "rb") as handle:
                    args = handle.read().split(b"\0")
            except OSError:
                continue
            if os.path.basename(args[0]) not in CLIENT_NAMES or b"--appid" not in args[:-1]:
                continue
            if appid is None or args[args.index(b"--appid") + 1] == appid.encode():
                found.append(int(entry))
        return found

    def _signal(self, pids: List[int], number: int) -> None:
        for pid in pids:
            try:
                self.send(pid, number)
            except OSError as exc:
                self.log.error("Could not signal the streaming client %d: %s", pid, exc)

    def _other_holds(self) -> bool:
        try:
            with open(self._path(OTHER_MARKER), "r", encoding="ascii") as handle:
                pid = int(handle.read().strip())
        except (OSError, ValueError):
            return False
        return pid > 0 and os.path.isdir(os.path.join(self.paths.proc_root, str(pid)))

    def freeze(self, appid: str) -> None:
        if self.frozen or not self.paths.runtime_dir:
            return
        try:
            with self._locked():
                pids = self._targets(appid)
                if not pids:
                    return
                with open(self._path(OWN_MARKER), "w", encoding="ascii") as handle:
                    handle.write(str(os.getpid()))
                self.appid, self.frozen = appid, True
                self._signal(pids, signal.SIGSTOP)
                self.log.info("Froze the stream")
        except OSError as exc:
            self.log.error("Could not freeze the stream: %s", exc)

    def release(self) -> None:
        """Undoes our own freeze. Does nothing when we have not frozen the stream."""
        if not self.frozen:
            return
        try:
            with self._locked():
                try:
                    os.remove(self._path(OWN_MARKER))
                except FileNotFoundError:
                    pass
                if not self._other_holds():
                    self._signal(self._targets(self.appid), signal.SIGCONT)
                self.frozen = False
                self.log.info("Released the stream")
        except OSError as exc:
            self.log.error("Could not release the stream: %s", exc)

    def clean_up(self) -> None:
        """At start: a marker of ours that is still there means a previous run froze the stream and never let go."""
        if self.paths.runtime_dir and os.path.exists(self._path(OWN_MARKER)):
            self.appid, self.frozen = None, True
            self.release()
