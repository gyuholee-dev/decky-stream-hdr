"""Holds the stream still while a Steam menu covers it.

Stopping the streaming client's process drops the connection after about ten seconds, so it keeps running and only
a flag file is set. While it is there, the injection library (backend/src/sdl_hdr_shim.c) draws nothing, plays
silence and hands on no input. The file holds our PID, so that a flag left behind by a killed plugin counts for nothing."""
from __future__ import annotations

import logging
import os

from .paths import Paths


class Freezer:
    def __init__(self, paths: Paths, logger: logging.Logger):
        self.paths = paths
        self.log = logger
        self.frozen = False

    def freeze(self) -> None:
        if self.frozen or not self.paths.render_pause:
            return
        try:
            tmp = self.paths.render_pause + ".tmp"
            with open(tmp, "w", encoding="ascii") as handle:
                handle.write("%d\n" % os.getpid())
            os.chmod(tmp, 0o644)  # read by the client, which runs as the user
            os.replace(tmp, self.paths.render_pause)
        except OSError as exc:
            self.log.error("Could not freeze the stream: %s", exc)
            return
        self.frozen = True
        self.log.info("Froze the stream")

    def release(self) -> None:
        """Undoes our own freeze. Does nothing when we have not frozen the stream."""
        if self.frozen and self._remove():
            self.frozen = False
            self.log.info("Released the stream")

    def clean_up(self) -> None:
        """At start: nothing is frozen yet, whatever a previous run left behind."""
        if self.paths.render_pause:
            self._remove()

    def _remove(self) -> bool:
        try:
            os.remove(self.paths.render_pause)
        except FileNotFoundError:
            pass
        except OSError as exc:
            self.log.error("Could not release the stream: %s", exc)
            return False
        return True
