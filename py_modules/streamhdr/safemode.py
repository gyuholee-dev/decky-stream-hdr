"""Safe mode's trigger: Volume Up held while the wrapper is not in place yet.

The volume buttons come from an ordinary keyboard device, which InputPlumber leaves alone, so they can be
read while a boot is still bringing the controllers up. Every evdev device that has the key and can be read
is watched. The key is meant to be pressed after the boot logo appears: held at power-on it belongs to the
firmware.

Watching only runs between a start of Steam (or of the plugin) and the moment the wrapper goes in. The
devices are looked at again every RESCAN_SECONDS while watching: they may appear late, and a device that
another program has grabbed sends us no events but still tells which keys are down.
"""
from __future__ import annotations

import asyncio
import fcntl
import logging
import os
from typing import Callable, Dict, Iterable, List, Optional

HOLD_SECONDS = 3.0
RESCAN_SECONDS = 1.0
# Watching ends by itself after this long, in case the wrapper never goes in (Steam is not running, say).
LIMIT_SECONDS = 300.0

KEY_VOLUMEUP = 115
KEY_BYTES = 96  # room for every key code
EV_KEY = 0x01


def _ioc_read(number: int, size: int) -> int:
    return (2 << 30) | (size << 16) | (ord("E") << 8) | number


EVIOCGKEY = _ioc_read(0x18, KEY_BYTES)  # which keys are down now
EVIOCGBIT_KEY = _ioc_read(0x20 + EV_KEY, KEY_BYTES)  # which keys the device has


def has_bit(bits: bytes, code: int) -> bool:
    return bool(bits[code // 8] & (1 << (code % 8)))


def key_held(fd: int) -> bool:
    return has_bit(fcntl.ioctl(fd, EVIOCGKEY, bytes(KEY_BYTES)), KEY_VOLUMEUP)


def find_sources(dev_root: str = "/dev") -> List[str]:
    """The paths of the input devices."""
    folder = os.path.join(dev_root, "input")
    return [os.path.join(folder, name) for name in sorted(_names(folder)) if name.startswith("event")]


def _names(folder: str) -> Iterable[str]:
    try:
        return os.listdir(folder)
    except OSError:
        return []


def open_source(path: str) -> Optional[int]:
    """A non-blocking descriptor for the device, or None when it cannot be read or lacks the key."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return None  # no permission (yet), or gone
    try:
        if has_bit(fcntl.ioctl(fd, EVIOCGBIT_KEY, bytes(KEY_BYTES)), KEY_VOLUMEUP):
            return fd
    except OSError:
        pass
    os.close(fd)
    return None


class KeyWatcher:
    """Calls on_held() once Volume Up has been down for HOLD_SECONDS on one device, then stops.

    All methods belong to the event loop's thread."""

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        on_held: Callable[[], None],
        logger: Optional[logging.Logger] = None,
        find: Callable[[], List[str]] = find_sources,
        opener: Callable[[str], Optional[int]] = open_source,
        state_of: Callable[[int], bool] = key_held,
        hold: float = HOLD_SECONDS,
        rescan: float = RESCAN_SECONDS,
        limit: float = LIMIT_SECONDS,
    ):
        self._loop = loop
        self._on_held = on_held
        self._log = logger or logging.getLogger("streamhdr")
        self._find = find
        self._opener = opener
        self._state_of = state_of
        self._hold = hold
        self._rescan = rescan
        self._limit = limit
        self._limit_timer: Optional[asyncio.TimerHandle] = None
        self._sources: Dict[str, int] = {}  # path -> descriptor
        self._held: Dict[str, bool] = {}
        self._scan_timer: Optional[asyncio.TimerHandle] = None
        self._hold_timer: Optional[asyncio.TimerHandle] = None
        self._running = False
        self._stop_on_release = False

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> None:
        self._stop_on_release = False
        if self._limit_timer is not None:
            self._limit_timer.cancel()
        self._limit_timer = self._loop.call_later(self._limit, self.finish)
        if not self._running:
            self._running = True
            self._scan()

    def finish(self) -> None:
        """The wrapper is going in: stop watching, unless the key is down right now, in which case the
        hold that has begun is allowed to complete."""
        if any(self._held.values()):
            self._stop_on_release = True
        else:
            self.stop()

    def stop(self) -> None:
        if self._running:
            self._log.info("No longer watching for Volume Up")
        self._running = False
        for timer in (self._scan_timer, self._hold_timer, self._limit_timer):
            if timer is not None:
                timer.cancel()
        self._scan_timer = self._hold_timer = self._limit_timer = None
        for path in list(self._sources):
            self._drop(path)

    def _scan(self) -> None:
        for path in self._find():
            if path in self._sources:
                continue
            fd = self._opener(path)
            if fd is None:
                continue
            self._sources[path] = fd
            self._log.info("Watching %s for Volume Up", path)
            self._loop.add_reader(fd, self._readable, path)
        for path in list(self._sources):
            if path in self._sources:  # a reading may have ended the watching
                self._read_state(path)
        if self._running:
            self._scan_timer = self._loop.call_later(self._rescan, self._scan)

    def _drop(self, path: str) -> None:
        fd = self._sources.pop(path)
        self._held.pop(path, None)
        self._loop.remove_reader(fd)
        try:
            os.close(fd)
        except OSError:
            pass

    def _read_state(self, path: str) -> None:
        try:
            self._held[path] = self._state_of(self._sources[path])
        except OSError:
            return
        self._update()

    def _readable(self, path: str) -> None:
        if path not in self._sources:
            return
        try:
            data = os.read(self._sources[path], 4096)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            data = b""
        if data:
            self._read_state(path)
        else:  # unplugged
            self._drop(path)
            self._update()

    def _update(self) -> None:
        if any(self._held.values()):
            if self._hold_timer is None:
                self._hold_timer = self._loop.call_later(self._hold, self._fire)
            return
        if self._hold_timer is not None:
            self._hold_timer.cancel()
            self._hold_timer = None
        if self._stop_on_release:
            self.stop()

    def _fire(self) -> None:
        self._hold_timer = None
        self.stop()
        self._log.info("Volume Up held: entering safe mode")
        self._on_held()
