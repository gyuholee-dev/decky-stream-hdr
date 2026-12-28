"""Event sources that replace polling.

* inotify tells us when a file we care about changes: the stream event file the wrapper writes, and the
  files the wrapper relies on (so a Steam restart that restores the original client is noticed at once).
* pidfd tells us when the streaming client process ends.

Nothing here wakes up on a timer, except one quiet period that merges a burst of file events into one call.
The call only comes after the files have been quiet for QUIET_SECONDS: Steam checks the streaming client's size
every time it starts and restarts itself to repair it, so putting the wrapper back the moment Steam restores the
original makes Steam repair it again, over and over. Waiting until Steam is done breaks that loop.
"""
from __future__ import annotations

import asyncio
import ctypes
import ctypes.util
import logging
import os
import struct
import threading
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Set, Tuple

from .gamescope import other_app_in_front, parse_property, viewer_shown
from .paths import Paths

CLIENT_NAMES = ("streaming_client", "streaming_client.real")
STEAM_NAME = "steam"  # the Steam client process: .../steamrt64/steam
STEAM_DIR = "steamrt64"

# How long the wrapper's files must stay unchanged before the plugin checks them. Steam restarts itself about
# 25 seconds after it repairs the client, so this must not be shorter than that. The plugin also puts the
# original client back whenever Steam ends, so this wait is only a second line of defence.
QUIET_SECONDS = 30.0
# While Steam is not running the check repeats, waiting longer each time up to this many seconds.
MAX_ABSENT_SECONDS = 30.0

IN_MODIFY = 0x2
IN_ATTRIB = 0x4
IN_CLOSE_WRITE = 0x8
IN_MOVED_FROM = 0x40
IN_MOVED_TO = 0x80
IN_CREATE = 0x100
IN_DELETE = 0x200
IN_OPEN = 0x20  # a file was opened, which is what starting a program does first

# What it takes for a file to appear, change or disappear.
WRITTEN = IN_CLOSE_WRITE | IN_MOVED_TO | IN_CREATE
REMOVED = IN_DELETE | IN_MOVED_FROM
ANY_CHANGE = WRITTEN | REMOVED | IN_ATTRIB

# After the streaming client is launched, this long passes before we look at what is running: the process
# has to be through its exec by then, so that its library list can be read.
LAUNCH_SETTLE_SECONDS = 1.0
# The streaming client writes its log in bursts; one look covers the lines of a burst.
LOG_SETTLE_SECONDS = 0.2

_HEADER = struct.Struct("iIII")  # wd, mask, cookie, name length


class FileEvent(NamedTuple):
    directory: str
    name: str
    mask: int


def parse_events(data: bytes) -> List[tuple]:
    """Splits what read() returned from an inotify descriptor into (watch id, mask, name)."""
    events = []
    offset = 0
    while offset + _HEADER.size <= len(data):
        wd, mask, _cookie, length = _HEADER.unpack_from(data, offset)
        offset += _HEADER.size
        name = data[offset : offset + length].split(b"\0", 1)[0].decode("utf-8", "replace")
        offset += length
        events.append((wd, mask, name))
    return events


class Inotify:
    """A thin inotify wrapper that reports events from the asyncio loop."""

    def __init__(self, loop: asyncio.AbstractEventLoop, callback: Callable[[FileEvent], None]):
        self._loop = loop
        self._callback = callback
        self._libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)
        self._fd = self._libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self._fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1 failed")
        self._directories: Dict[int, str] = {}
        loop.add_reader(self._fd, self._readable)

    def watch(self, directory: str, mask: int) -> bool:
        """Starts watching a folder. False when that is not possible, for example it does not exist yet."""
        wd = self._libc.inotify_add_watch(self._fd, directory.encode(), mask)
        if wd < 0:
            return False
        self._directories[wd] = directory
        return True

    def unwatch(self, directory: str) -> None:
        for wd, watched in list(self._directories.items()):
            if watched == directory:
                self._libc.inotify_rm_watch(self._fd, wd)
                del self._directories[wd]

    def _readable(self) -> None:
        try:
            data = os.read(self._fd, 65536)
        except (BlockingIOError, InterruptedError):
            return
        for wd, mask, name in parse_events(data):
            directory = self._directories.get(wd)
            if directory is not None and name:
                self._callback(FileEvent(directory, name, mask))

    def close(self) -> None:
        if self._fd >= 0:
            self._loop.remove_reader(self._fd)
            os.close(self._fd)
            self._fd = -1


def outside_game_mode(pid: int, proc_root: str = "/proc") -> bool:
    """True for a process that runs without gamescope (Desktop Mode): its streams are none of the plugin's business."""
    try:
        with open(os.path.join(proc_root, str(pid), "environ"), "rb") as handle:
            environ = handle.read()
    except OSError:
        return False
    return bool(environ) and b"\0GAMESCOPE_WAYLAND_DISPLAY=" not in b"\0" + environ


def find_streaming_pid(proc_root: str = "/proc") -> Optional[int]:
    """The pid of the running streaming client, if there is one. Used once at start, not repeatedly."""
    try:
        entries = os.listdir(proc_root)
    except OSError:
        return None
    for entry in entries:
        if entry.isdigit() and is_streaming_client(int(entry), proc_root) and not outside_game_mode(int(entry), proc_root):
            return int(entry)
    return None


SHELL_NAMES = ("sh", "bash", "dash")
SHIM_MARK = b"sdl_hdr_shim"  # part of the injected library's name, as found in a wrapped client's LD_PRELOAD


def find_unapplied_pid(proc_root: str = "/proc") -> Optional[int]:
    """The pid of a running streaming client that was started without the plugin's library, if there is one.

    The shell of the wrapper script is not counted: it has not loaded the library yet but is about to."""
    try:
        entries = os.listdir(proc_root)
    except OSError:
        return None
    for entry in entries:
        if not entry.isdigit():
            continue
        try:
            with open(os.path.join(proc_root, entry, "cmdline"), "rb") as handle:
                name = os.path.basename(handle.read(4096).split(b"\0")[0].decode("utf-8", "replace"))
            if name not in CLIENT_NAMES:
                continue
            with open(os.path.join(proc_root, entry, "environ"), "rb") as handle:
                environ = handle.read()
        except OSError:
            continue
        if SHIM_MARK not in environ and not outside_game_mode(int(entry), proc_root):
            return int(entry)
    return None


def is_streaming_client(pid: int, proc_root: str = "/proc") -> bool:
    """True for the streaming client, whether it is the original binary or still the wrapper script.

    The wrapper reports a start just before it execs the real client, so for a moment the process is the shell
    running the script: its command line is "/bin/sh /path/streaming_client ...". That counts too."""
    try:
        with open(os.path.join(proc_root, str(pid), "cmdline"), "rb") as handle:
            parts = handle.read(4096).split(b"\0")
    except OSError:
        return False
    names = [os.path.basename(part.decode("utf-8", "replace")) for part in parts[:2]]
    if names[0] in CLIENT_NAMES:
        return True
    return names[0] in SHELL_NAMES and len(names) > 1 and names[1] in CLIENT_NAMES


def is_steam_client(pid: int, proc_root: str = "/proc") -> bool:
    """True for the Steam client itself (.../steamrt64/steam), not for its helpers or scripts."""
    try:
        with open(os.path.join(proc_root, str(pid), "cmdline"), "rb") as handle:
            first = handle.read(4096).split(b"\0", 1)[0].decode("utf-8", "replace")
    except OSError:
        return False
    return os.path.basename(first) == STEAM_NAME and os.path.basename(os.path.dirname(first)) == STEAM_DIR


def find_steam_pids(proc_root: str = "/proc") -> List[int]:
    try:
        entries = os.listdir(proc_root)
    except OSError:
        return []
    return [int(entry) for entry in entries if entry.isdigit() and is_steam_client(int(entry), proc_root)]


def desktop_mode(proc_root: str = "/proc") -> bool:
    """True when Steam runs without gamescope (Desktop Mode, Big Picture included): the plugin does nothing then.
    False while no Steam runs, so that nothing is held back in a Game Mode that is still starting."""
    pids = find_steam_pids(proc_root)
    return bool(pids) and all(outside_game_mode(pid, proc_root) for pid in pids)


def parent_pid(pid: int, proc_root: str = "/proc") -> Optional[int]:
    try:
        with open(os.path.join(proc_root, str(pid), "stat"), "rb") as handle:
            return int(handle.read(4096).decode("utf-8", "replace").rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return None


def describe_process(pid: int, proc_root: str = "/proc") -> str:
    """Parent pid and the start of the command line, to tell Steam's processes apart in the log."""
    try:
        with open(os.path.join(proc_root, str(pid), "stat"), "rb") as handle:
            ppid = handle.read(4096).decode("utf-8", "replace").rsplit(")", 1)[1].split()[1]
        with open(os.path.join(proc_root, str(pid), "cmdline"), "rb") as handle:
            args = handle.read(4096).split(b"\0")
    except (OSError, IndexError):
        return "?"
    shown = " ".join(a.decode("utf-8", "replace") for a in args[:8])
    return "parent %s: %s" % (ppid, shown[:300])


def process_age(pid: int, proc_root: str = "/proc") -> Optional[float]:
    """Seconds since the process started, or None when that cannot be read."""
    try:
        with open(os.path.join(proc_root, str(pid), "stat"), "rb") as handle:
            data = handle.read(4096).decode("utf-8", "replace")
        # The command name sits in parentheses and may hold spaces: the fields continue after the last ")".
        fields = data.rsplit(")", 1)[1].split()
        start_ticks = int(fields[19])  # field 22 of the stat line: start time in clock ticks since boot
        with open(os.path.join(proc_root, "uptime"), "r", encoding="ascii") as handle:
            uptime = float(handle.read().split()[0])
        return uptime - start_ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError):
        return None


def parse_appid(cmdline: bytes) -> Optional[str]:
    """The game in the streaming client's arguments (Steam gives "--appid 1234"), or None."""
    args = cmdline.split(b"\0")
    for name, value in zip(args, args[1:]):
        if name == b"--appid" and value.isdigit() and int(value) > 0:
            return value.decode("ascii")
    return None


def parse_start_event(text: str) -> Optional[int]:
    """The pid in a line like "start 1234" or "start 1234 5678" written by the wrapper, or None."""
    parts = text.split()
    if len(parts) in (2, 3) and parts[0] == "start" and parts[1].isdigit():
        return int(parts[1])
    return None


def parse_event_appid(text: str) -> Optional[str]:
    """The game in the wrapper's line "start <pid> <appid>", or None."""
    parts = text.split()
    if len(parts) == 3 and parse_start_event(text) is not None and parts[2].isdigit() and int(parts[2]) > 0:
        return parts[2]
    return None


class Events:
    """Turns file and process events into two callbacks.

    on_streaming(True/False) is called when a stream starts or ends.
    on_files_changed() is called once the files the wrapper relies on were created, changed or removed and
    then stayed quiet for `debounce` seconds (every new change starts the wait again). While Steam is not
    running it is called again after every quiet period, so the wrapper goes in once Steam is up.
    The check also waits until the youngest Steam client process is `debounce` seconds old: Steam checks the
    streaming client when it starts, so the wrapper must not go in before that and its restart are over.
    on_steam_exit() is called when a Steam client process ends: Steam checks the streaming client's size
    every time it starts, so the original has to be back in place before the next start.
    """

    def __init__(
        self,
        paths: Paths,
        loop: asyncio.AbstractEventLoop,
        on_streaming: Callable[[bool], None],
        on_files_changed: Callable[[], None],
        on_steam_exit: Optional[Callable[[], None]] = None,
        logger: Optional[logging.Logger] = None,
        inotify_factory: Callable[..., Inotify] = Inotify,
        pidfd_open: Optional[Callable[[int], int]] = None,
        proc_root: str = "/proc",
        debounce: float = QUIET_SECONDS,
        age_of: Optional[Callable[[int], Optional[float]]] = None,
        delay: Optional[Callable[[], float]] = None,
        on_unapplied_end: Callable[[], None] = lambda: None,
        on_stream_launch: Callable[[], None] = lambda: None,
        on_client_log: Callable[[], None] = lambda: None,
        screen_spy: Optional[Callable[[], Any]] = None,
        on_screen: Callable[[bool, bool], None] = lambda viewer, other_app: None,
    ):
        self._paths = paths
        self._loop = loop
        self._on_streaming = on_streaming
        self._on_files_changed = on_files_changed
        self._on_steam_exit = on_steam_exit
        self._log = logger or logging.getLogger("streamhdr")
        self._inotify_factory = inotify_factory
        self._pidfd_open = pidfd_open or getattr(os, "pidfd_open", None)
        self._proc_root = proc_root
        self._on_unapplied_end = on_unapplied_end
        self._on_stream_launch = on_stream_launch
        self._on_client_log = on_client_log
        self._screen_spy = screen_spy  # starts the process that follows the screen (gamescope.watch_screen)
        self._on_screen = on_screen
        self._screen_process: Any = None
        self._screen_text = b""
        self._screen: Dict[str, List[int]] = {}
        self._log_timer: Optional[asyncio.TimerHandle] = None
        self._launch_timer: Optional[asyncio.TimerHandle] = None
        self._unapplied_fd: Optional[int] = None
        self._unapplied_lock = threading.Lock()
        self._delay = delay or (lambda: debounce)  # how long to wait: the controller may change it
        self._absent_interval = 0.0  # how long to wait before looking again while Steam is not running
        self._age_of = age_of or (lambda pid: process_age(pid, proc_root))
        self._inotify: Optional[Inotify] = None
        self._tracked_pid: Optional[int] = None
        self._event_game: Tuple[Optional[int], Optional[str]] = (None, None)  # from the wrapper: pid, app id
        self._tracked_fd: Optional[int] = None
        self._steam_parent: Dict[int, Optional[int]] = {}  # pid -> its parent when we found it
        self._steam_info: Dict[int, str] = {}  # pid -> parent and command line, for the log
        self._steam_fds: Dict[int, int] = {}  # pid -> pidfd of every Steam client process we know about
        self._streaming = False
        self._timer: Optional[asyncio.TimerHandle] = None
        self._client_dir = os.path.dirname(paths.client)
        self._event_name = os.path.basename(paths.stream_event)
        self._client_names: Set[str] = {os.path.basename(paths.client), os.path.basename(paths.real)}
        self._data_names: Set[str] = {os.path.basename(paths.shim), os.path.basename(paths.flag), os.path.basename(paths.lsfg_flag), os.path.basename(paths.upscale_flag)}

    # -- lifecycle -------------------------------------------------------

    def start(self) -> None:
        os.makedirs(self._paths.data_dir, exist_ok=True)
        try:
            self._inotify = self._inotify_factory(self._loop, self._on_file_event)
        except OSError as exc:
            self._log.error("Cannot watch files (%s); stream and wrapper changes will not be noticed", exc)
            return
        if not self._inotify.watch(self._paths.data_dir, WRITTEN | REMOVED):
            self._log.error("Cannot watch %s", self._paths.data_dir)
        if not self._inotify.watch(self._client_dir, ANY_CHANGE | IN_OPEN):
            self._log.warning("Cannot watch %s yet; start Steam once and reload the plugin", self._client_dir)
        # A stream may already be running when the plugin starts: look once.
        # One that runs without our library is not a stream of ours (see watch_unapplied_stream).
        pid = find_streaming_pid(self._proc_root)
        if pid is not None and pid != find_unapplied_pid(self._proc_root):
            self._track(pid)
        self._track_steam()

    def stop(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        if self._launch_timer is not None:
            self._launch_timer.cancel()
            self._launch_timer = None
        self._watch_client_log(False)
        self._watch_screen(False)
        self._untrack()
        self._forget_unapplied()
        self._streaming = False  # or the next stream after a restart of the watching would go unnoticed
        for pid in list(self._steam_fds):
            self._forget_steam(pid)
        if self._inotify is not None:
            self._inotify.close()
            self._inotify = None

    def stream_pid(self) -> Optional[int]:
        """The process of the tracked stream."""
        return self._tracked_pid

    def stream_appid(self) -> Optional[str]:
        """The app id of the game that the tracked stream shows. May be called from a worker thread."""
        pid = self._tracked_pid
        if pid is None:
            return None
        if self._event_game[0] == pid and self._event_game[1]:
            return self._event_game[1]
        # A stream that was already running when the plugin started: its arguments say it.
        try:
            with open(os.path.join(self._proc_root, str(pid), "cmdline"), "rb") as handle:
                return parse_appid(handle.read())
        except OSError:
            return None

    # -- what is on screen -----------------------------------------------

    def _watch_screen(self, streaming: bool) -> None:
        """The screen is followed only while a stream runs: there is no color adjustment to lift otherwise."""
        process, self._screen_process = self._screen_process, None
        if process is not None:
            self._loop.remove_reader(process.stdout.fileno())
            process.kill()
            process.wait()
            process.stdout.close()
        if not streaming or self._screen_spy is None:
            return
        try:
            self._screen_process = self._screen_spy()
        except OSError as exc:
            self._log.error("Cannot follow what is on screen: %s", exc)
            return
        self._screen_text = b""
        self._screen = {}
        self._loop.add_reader(self._screen_process.stdout.fileno(), self._read_screen)

    def _read_screen(self) -> None:
        data = os.read(self._screen_process.stdout.fileno(), 4096)
        if not data:  # xprop ended, so nothing says any more that something else is shown
            self._watch_screen(False)
            self._on_screen(False, False)
            return
        *lines, self._screen_text = (self._screen_text + data).split(b"\n")
        if not lines:
            return
        for line in lines:
            name, values = parse_property(line.decode("utf-8", "replace"))
            self._screen[name] = values
        self._on_screen(viewer_shown(self._screen), other_app_in_front(self._screen, self._tracked_pid))

    # -- file events -----------------------------------------------------

    def _watch_client_log(self, streaming: bool) -> None:
        """The client's log is followed only while a stream runs: it says the size of the video."""
        if self._log_timer is not None:
            self._log_timer.cancel()
            self._log_timer = None
        if self._inotify is None or not self._paths.client_log:
            return
        directory = os.path.dirname(self._paths.client_log)
        if streaming:
            self._inotify.watch(directory, IN_MODIFY)
        else:
            self._inotify.unwatch(directory)

    def _fire_client_log(self) -> None:
        self._log_timer = None
        self._on_client_log()

    def _on_file_event(self, event: FileEvent) -> None:
        if event.mask & IN_MODIFY:
            # Not restarted by further lines: a log that keeps growing must not put the look off for ever.
            if self._log_timer is None and os.path.join(event.directory, event.name) == self._paths.client_log:
                self._log_timer = self._loop.call_later(LOG_SETTLE_SECONDS, self._fire_client_log)
            return
        if event.mask & IN_OPEN:
            # The streaming client is being opened, which is what Steam does to start it (it may also look at the
            # file otherwise). With the plugin in place it is the wrapper, without it the original: either way
            # the controller looks once, shortly after, for a stream that has no plugin.
            if event.directory == self._client_dir and event.name == os.path.basename(self._paths.client):
                self._schedule_launch_check()
            return
        if event.directory == self._paths.data_dir:
            if event.name == self._event_name and event.mask & WRITTEN:
                self._read_stream_event()
            elif event.name in self._data_names:
                self._schedule_files_changed()
        elif event.directory == self._client_dir and event.name in self._client_names:
            self._schedule_files_changed()

    def _read_stream_event(self) -> None:
        try:
            with open(self._paths.stream_event, "r", encoding="utf-8") as handle:
                line = handle.read(256)
        except OSError:
            return
        pid = parse_start_event(line)
        if pid is not None:
            self._event_game = (pid, parse_event_appid(line))
            self._track(pid)

    def _schedule_launch_check(self) -> None:
        if self._launch_timer is not None:
            self._launch_timer.cancel()
        self._launch_timer = self._loop.call_later(LAUNCH_SETTLE_SECONDS, self._fire_launch_check)

    def _fire_launch_check(self) -> None:
        self._launch_timer = None
        self._on_stream_launch()

    def request_check(self) -> None:
        """Ask for a check once things have been quiet for a while (used right after the plugin starts)."""
        self._schedule_files_changed()

    def _schedule_files_changed(self) -> None:
        """Waits for the files to stay quiet: each new event starts the wait again."""
        if self._timer is not None:
            self._timer.cancel()
        self._timer = self._loop.call_later(self._delay(), self._fire_files_changed)

    def _fire_files_changed(self) -> None:
        self._timer = None
        self._track_steam()  # a Steam that started since we last looked
        remaining = self._steam_wait()
        if remaining > 0:  # Steam is still young: wait until it has been up long enough
            self._timer = self._loop.call_later(remaining + 0.01, self._fire_files_changed)
            return
        self._on_files_changed()
        if self._steam_fds:
            self._absent_interval = 0.0
        else:
            # Nothing to repair yet: look again once Steam may be up, a little less often each time.
            self._absent_interval = min(self._absent_interval * 2, MAX_ABSENT_SECONDS) or self._delay()
            self._timer = self._loop.call_later(self._absent_interval, self._fire_files_changed)

    def seconds_to_wait(self) -> float:
        """For changes made from the panel: how long until a Steam that just started has been up long enough."""
        self._track_steam()
        return self._steam_wait()

    # -- a stream that started before the plugin was in place ---------------

    def watch_unapplied_stream(self) -> bool:
        """True while a stream that started without the plugin runs. Looked for only when asked; once found,
        its end is waited for. May be called from a worker thread."""
        with self._unapplied_lock:
            return self._watch_unapplied_locked()

    def _watch_unapplied_locked(self) -> bool:
        if self._unapplied_fd is not None:
            return True
        pid = find_unapplied_pid(self._proc_root)
        if pid is None or self._pidfd_open is None:
            return False
        try:
            fd = self._pidfd_open(pid)
        except OSError:
            return False  # it has just ended
        self._unapplied_fd = fd
        self._loop.call_soon_threadsafe(self._loop.add_reader, fd, self._unapplied_ended)
        return True

    def _forget_unapplied(self) -> None:
        with self._unapplied_lock:
            if self._unapplied_fd is None:
                return
            self._loop.remove_reader(self._unapplied_fd)
            os.close(self._unapplied_fd)
            self._unapplied_fd = None

    def _unapplied_ended(self) -> None:
        self._forget_unapplied()
        self._on_unapplied_end()

    def _steam_wait(self) -> float:
        """Seconds until the youngest Steam client process is old enough; 0 when there is none or its age is unknown."""
        ages = [age for age in (self._age_of(pid) for pid in self._steam_fds) if age is not None]
        if not ages:
            return 0.0
        return max(0.0, self._delay() - min(ages))

    # -- the Steam client process ----------------------------------------------

    def steam_running(self) -> bool:
        return bool(self._steam_fds)

    def _track_steam(self) -> None:
        if self._pidfd_open is None:
            return
        for pid in find_steam_pids(self._proc_root):
            if pid in self._steam_fds:
                continue
            try:
                fd = self._pidfd_open(pid)
            except OSError:
                continue  # already gone
            self._steam_fds[pid] = fd
            self._steam_info[pid] = describe_process(pid, self._proc_root)
            self._steam_parent[pid] = parent_pid(pid, self._proc_root)
            self._loop.add_reader(fd, self._steam_ended, pid)

    def _forget_steam(self, pid: int) -> None:
        fd = self._steam_fds.pop(pid, None)
        if fd is None:
            return
        self._loop.remove_reader(fd)
        try:
            os.close(fd)
        except OSError:
            pass

    def _steam_ended(self, pid: int) -> None:
        self._forget_steam(pid)
        self._log.info("Steam client process %d ended (%s)", pid, self._steam_info.pop(pid, "?"))
        # A Steam client process that a running Steam client started (the one that ran a game, for example) can
        # end while Steam goes on. Putting the original client back then would take the wrapper out of a Steam
        # that still runs, and the plugin would not be ready again for a while. Only a client that no other
        # Steam client started ends Steam.
        parent = self._steam_parent.pop(pid, None)
        if parent is not None and parent in find_steam_pids(self._proc_root):
            self._log.info("It was started by Steam client process %d, which still runs: Steam has not ended", parent)
            return
        if self._on_steam_exit is not None:
            self._on_steam_exit()
        self._track_steam()
        # The next Steam needs the wrapper. No file changes when the original was already in place (after
        # Desktop Mode, for one), so the check has to be asked for here.
        self.request_check()

    # -- the streaming client process --------------------------------------

    def _track(self, pid: int) -> None:
        if pid == self._tracked_pid:
            return
        if not is_streaming_client(pid, self._proc_root) or self._pidfd_open is None:
            if self._pidfd_open is None:
                self._log.error("This Python cannot wait for a process to end (no pidfd_open)")
            return
        try:
            fd = self._pidfd_open(pid)
        except OSError:
            return  # the process is already gone
        self._untrack()
        self._tracked_pid, self._tracked_fd = pid, fd
        self._loop.add_reader(fd, self._ended, pid)
        self._set_streaming(True)

    def _ended(self, pid: int) -> None:
        if pid != self._tracked_pid:
            return
        self._untrack()
        self._set_streaming(False)

    def _untrack(self) -> None:
        if self._tracked_fd is not None:
            self._loop.remove_reader(self._tracked_fd)
            try:
                os.close(self._tracked_fd)
            except OSError:
                pass
        self._tracked_pid = self._tracked_fd = None

    def _set_streaming(self, streaming: bool) -> None:
        if streaming != self._streaming:
            self._streaming = streaming
            self._watch_client_log(streaming)
            self._watch_screen(streaming)
            self._on_streaming(streaming)
