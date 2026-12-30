"""Ties settings, the wrapper and gamescope together. main.py only forwards calls here."""
from __future__ import annotations

import logging
import os
import shutil
import threading
import time
from collections import deque
from typing import Any, Callable, Deque, Dict, List, Optional

from . import clientconfig, gamescope, look, lsfg, options, paperwhite, streaminfo, wrapper
from .errors import info_for
from .paths import Paths
from .settings import Settings

# Steam repairs the streaming client whenever it starts and finds the wrapper. If it has had to restore the
# original this many times within this many seconds, we stop putting the wrapper back: that is a fight with
# Steam, and Steam's repair also restarts the whole client.
MAX_RESTORES = 3
RESTORE_WINDOW_SECONDS = 600.0

# How long the wrapper's files must stay quiet, and how old Steam must be, before the wrapper goes in.
# Steam checks the streaming client as it starts, so even when we know the original client was in place it
# is given this long. When the wrapper may have been there at Steam's start (it was left behind by a power
# cut, say), Steam repairs the client and restarts itself about 25 seconds later, so we wait longer.
SETTLE_CLEAN_SECONDS = 15.0
SETTLE_UNSURE_SECONDS = 30.0


class Controller:
    def __init__(
        self,
        paths: Paths,
        settings: Settings,
        logger: Optional[logging.Logger] = None,
        gamescope_api: Any = gamescope,
        clock: Callable[[], float] = time.monotonic,
        steam_running: Callable[[], bool] = lambda: True,
    ):
        self.paths = paths
        self.settings = settings
        # Requests come from worker threads, and a slider held down sends many of them at once. One at a
        # time, so that the last one to be applied is the last one that was set, and so that one request
        # does not delete a color table another has just handed to gamescope.
        self._lock = threading.RLock()
        self.log = logger or logging.getLogger("streamhdr")
        self.gs = gamescope_api
        self.error: Optional[Dict[str, Any]] = None
        self.look_error: Optional[Dict[str, Any]] = None
        self.paper_white_error: Optional[Dict[str, Any]] = None
        self.streaming = False
        self._overlay_open = False  # Steam's interface covers the screen
        self._viewer_open = False  # a screenshot viewer is shown, which must not be color adjusted or analyzed
        self._other_app = False  # a game other than the stream is in front, which must not be either
        self.missed_stream = False  # a stream that started without the plugin is still running
        self.find_unapplied: Callable[[], bool] = lambda: False  # see Events.watch_unapplied_stream
        self.find_appid: Callable[[], Optional[str]] = lambda: None  # see Events.stream_appid
        self.find_pid: Callable[[], Optional[int]] = lambda: None  # see Events.stream_pid
        self._stream_paper_white = 0  # the paper white the running stream started with
        # The visualization chosen in the panel. It is an override laid over whatever is drawn otherwise (Steam's
        # developer menu included), so it starts at "off" and does not reflect what others have turned on.
        self._visualization = "off"
        self._visualization_set = False  # True while a visualization turned on here may be showing
        self._listeners: List[Callable[[Dict[str, Any]], None]] = []
        self._look_applied = False  # True while the color LUT atom is set by us
        self._scaled_from = None  # the display's size, while the stream's X screen is smaller because of us
        self._render_size = None  # the size we gave that screen
        self._closed = False  # unloading: the wrapper does not go back in
        self._clock = clock
        self.steam_running = steam_running  # the wrapper only goes in while Steam is up (see maintain)
        self.desktop: Callable[[], bool] = lambda: False  # Desktop Mode: nothing is done (see Events.desktop_mode)
        self.steam_wait: Callable[[], float] = lambda: 0.0  # seconds until Steam has been up long enough
        self._wrapped_before = False  # we have put the wrapper in place at least once in this run
        self._restores: Deque[float] = deque()  # when Steam put the original back after we had wrapped it
        self._gave_up = False
        self._clean = False  # the original client was in place when the current Steam started
        self.lsfg_checker = lsfg.Checker()
        self._lsfg = lsfg.Check("lsfg_missing")  # whether frame generation can work (see lsfg.check)

    # -- lifecycle -------------------------------------------------------

    def start(self) -> None:
        self._apply_input_block()  # nothing is blocked yet, whatever a previous run left behind
        """Called when the plugin backend loads: make everything match the saved settings.

        The wrapper itself is not installed here. The plugin usually loads while Steam is still starting, and
        Steam repairs a modified streaming client at startup, so the first install waits until the files have
        been quiet for a while (the caller asks for that check once its event watching is running)."""
        if self.desktop():
            self._restore_client()
            return
        self._clear_stale_look()
        self._clear_stale_visualization()
        self._restore_preemptive_upscale()
        if self.safe:
            self._restore_client()
            return
        self._prepare()

    def _prepare(self) -> None:
        """Everything the wrapper will need once it is in."""
        self.apply_paper_white()
        self.refresh_lsfg()
        wrapper.set_enabled(self.paths, bool(self.settings.get("hdr_enabled")))
        self._write_lsfg_flag()
        self._write_upscale_flag()
        self._clean = wrapper.is_elf(self.paths.client)

    def _restore_client(self) -> None:
        try:
            if wrapper.restore(self.paths):
                self.log.info("Restored the original streaming client")
        except OSError as exc:
            self.error = info_for("file_operation_failed", str(exc))
            self.log.error("Could not restore the streaming client: %s", exc)

    # -- safe mode ---------------------------------------------------------

    @property
    def safe(self) -> bool:
        return os.path.isfile(self.paths.safe_mode)

    def enter_safe_mode(self) -> None:
        """Stop doing anything until the user ends it, also after a restart of the device."""
        with self._lock:
            self._enter_safe_mode_locked()

    def _enter_safe_mode_locked(self) -> None:
        try:
            os.makedirs(self.paths.data_dir, exist_ok=True)
            with open(self.paths.safe_mode, "w", encoding="ascii"):
                pass
        except OSError as exc:
            self.log.error("Could not remember safe mode: %s", exc)
        self.error = self.look_error = self.paper_white_error = None
        self.streaming = self.missed_stream = False
        self._apply_input_block()
        self._clear_visualization()
        self._remove_look()
        self._restore_client()
        self._wrapped_before = False
        self.log.info("Safe mode is on")
        self._changed()

    def exit_safe_mode(self) -> Dict[str, Any]:
        """Back to normal. The wrapper goes in with the next check, as after a start."""
        try:
            if self.safe:
                os.remove(self.paths.safe_mode)
                self.log.info("Safe mode is off")
        except OSError as exc:
            self.error = info_for("file_operation_failed", str(exc))
            self.log.error("Could not end safe mode: %s", exc)
            return self.status()
        self.error = None
        self._retry_wrapper()
        self._prepare()
        return self.status()

    def stop(self) -> None:
        """Called when the plugin unloads: put Steam's original client and the display back."""
        with self._lock:
            self._stop_locked()

    def _stop_locked(self) -> None:
        self._closed = True
        self._apply_input_block()
        self._clear_visualization()
        self._remove_look()
        try:
            if wrapper.restore(self.paths):
                self.log.info("Restored the original streaming client")
        except OSError as exc:
            self.log.error("Could not restore the streaming client: %s", exc)

    def uninstall(self) -> None:
        with self._lock:
            self._uninstall_locked()

    def _uninstall_locked(self) -> None:
        self._closed = True
        self._apply_input_block()
        self._clear_visualization()
        self._remove_look()
        try:
            wrapper.uninstall(self.paths)
            self.gs.remove_effects()
            shutil.rmtree(self.paths.luts_dir, ignore_errors=True)
            for path in (self.paths.paper_white, self.paths.safe_mode):
                if os.path.exists(path):
                    os.remove(path)
            try:
                os.rmdir(self.paths.data_dir)  # only removes the folder when nothing else is in it
            except OSError:
                pass
            self.log.info("Removed all plugin files")
        except OSError as exc:
            self.error = info_for("file_operation_failed", str(exc))
            self.log.error("Cleanup failed: %s", exc)

    def set_overlay_open(self, open: bool) -> None:
        with self._lock:
            self._overlay_open = bool(open)
            self._apply_input_block()

    def set_screen(self, viewer_open: bool, other_app: bool) -> None:
        """The color adjustment and the HDR visualization are lifted while something other than the stream is
        shown: CaptureHDR's screenshot viewer, or a game started over the stream (see gamescope.watch_screen)."""
        with self._lock:
            if (self._viewer_open, self._other_app) == (viewer_open, other_app):
                return
            if self._viewer_open != viewer_open:
                self.log.info("Screenshot viewer %s", "shown" if viewer_open else "closed")
            if self._other_app != other_app:
                self.log.info("Another game is in front" if other_app else "The stream is in front again")
            lifted = self._viewer_open or self._other_app
            self._viewer_open, self._other_app = viewer_open, other_app
            if self.streaming and lifted != (viewer_open or other_app):
                self.apply_picture()

    def _apply_input_block(self) -> None:
        """Keeps the controller from the host while Steam's interface covers a stream. Only a stream on the second X
        screen needs it: on the first one, the client stops sending by itself (see the injected library)."""
        if not self.paths.input_block:
            return
        wanted = not self._closed and self.streaming and self._overlay_open and os.path.isfile(self.paths.stream_screen)
        try:
            if wanted:
                with open(self.paths.input_block, "w", encoding="ascii") as handle:
                    handle.write("%d\n" % os.getpid())
            elif os.path.exists(self.paths.input_block):
                os.remove(self.paths.input_block)
        except OSError as exc:
            self.log.error("Could not block the stream's input: %s", exc)

    def set_overlay_hotkey(self, value: str) -> None:
        with self._lock:
            if not self.desktop():
                self.settings.set_overlay_hotkey(value)

    def reset_settings(self) -> Dict[str, Any]:
        with self._lock:
            return self._reset_settings_locked()

    def _reset_settings_locked(self) -> Dict[str, Any]:
        """The Reset All Settings button: every option back to its default.

        While a stream is running the options that only apply at the next connection stay as they are."""
        if self.safe or self.desktop():
            return self.status()
        keep = {name: self.settings.get(name) for name in options.FROZEN_WHILE_STREAMING} if self.streaming else {}
        self.settings.reset(keep)
        self.apply_paper_white()
        if not self.streaming:
            self._retry_wrapper()
            self.apply_hdr(self.settings.get("hdr_enabled"))
        self._apply_look_setting()
        return self.status()

    # -- changing an option ------------------------------------------------

    def set_option(self, name: str, value: Any) -> Dict[str, Any]:
        with self._lock:
            return self._set_option_locked(name, value)

    def _set_option_locked(self, name: str, value: Any) -> Dict[str, Any]:
        """Applies one change from the panel. Unknown options and options that are frozen during a stream
        are ignored; the reply shows the state as it is, so the panel can show that nothing changed."""
        if self.safe or self.desktop() or name not in options.SPEC or (self.streaming and name in options.FROZEN_WHILE_STREAMING):
            return self.status()
        self.settings.set(name, options.snap(name, value))
        if name == "hdr_enabled":
            self._retry_wrapper()  # the user asked again, so a give-up no longer applies
            self.apply_hdr(self.settings.get(name))
        elif name == "lsfg_enabled":
            self._retry_wrapper()
            self.refresh_lsfg()
            self.apply_hdr(self.settings.get("hdr_enabled"))
        elif name == "paper_white":
            self.apply_paper_white()
            self._apply_look_setting()  # contrast is centered on the paper white
        elif name == "upscale_enabled":
            self._write_upscale_flag()
        else:
            self._apply_look_setting()
        return self.status()

    def set_game_profile(self, enabled: bool) -> Dict[str, Any]:
        """The panel's switch that gives the streamed game color settings of its own, or takes them away."""
        with self._lock:
            if not self.safe and self.streaming:
                self.settings.set_profile(bool(enabled))
                self._apply_look_setting()
            return self.status()

    # -- HDR toggle ------------------------------------------------------

    def apply_hdr(self, enabled: bool) -> None:
        """Bring the wrapper and the flag file in line with `enabled`, recording any problem.

        The wrapper is installed whether or not HDR is wanted: it tells the plugin when a stream starts, which
        the panel needs to lock the options and show the badge. Only the flag decides if it injects HDR."""
        if self.safe:
            return
        self.error = None
        try:
            self.apply_paper_white()  # the injected library reads it; it may have been removed
            if not wrapper.is_wrapper(self.paths.client) and self.steam_wait() > 0:
                # Steam has only just started: record the choice and leave the install to the pending check.
                wrapper.set_enabled(self.paths, enabled)
                self._write_lsfg_flag()
                self._write_upscale_flag()
                return
            result = wrapper.install(self.paths)
            self._wrapped_before = True
            if result != "ok":
                self.log.info("Streaming client wrapper %s", result)
            wrapper.set_enabled(self.paths, enabled)
            self._write_lsfg_flag()
            self._write_upscale_flag()
        except wrapper.WrapperError as exc:
            self.error = exc.info()
            self.log.error("Wrapper problem: %s", exc)
            wrapper.set_enabled(self.paths, False)
            wrapper.set_lsfg(self.paths, False)
            wrapper.set_upscale(self.paths, False)
        except OSError as exc:
            self.error = info_for("file_operation_failed", str(exc))
            self.log.error("File operation failed: %s", exc)

    # -- paper white -----------------------------------------------------

    def apply_paper_white(self) -> None:
        """Write the saved paper white where the injected library reads it."""
        self.paper_white_error = None
        try:
            # Always the global value: a game's own is reached through the color table, like a change during a stream.
            paperwhite.write_file(self.paths.paper_white, self.settings.get_global("paper_white"))
        except OSError as exc:
            self.paper_white_error = info_for("file_operation_failed", str(exc))
            self.log.error("Could not save the paper white: %s", exc)

    # -- frame generation --------------------------------------------------

    def refresh_lsfg(self) -> None:
        """Looks again at whether frame generation can work and puts the flag in line. Not while a stream is
        running: the check can run a short Vulkan program, and the files are in use."""
        if self.streaming or self.safe:
            return
        self.ensure_lsfg_profile()
        result = self.lsfg_checker.check(self.paths)
        with self._lock:
            changed = result != self._lsfg
            self._lsfg = result
        if changed:
            self.log.info("Frame generation: %s%s", result.reason, " (%s)" % result.kind if result.kind else "")
            self._write_lsfg_flag()
            self._changed()

    def _lsfg_wanted(self) -> bool:
        """Switched on, and known to work: otherwise it stays off whatever the switch says."""
        return bool(self.settings.get("lsfg_enabled")) and self._lsfg.reason == lsfg.READY

    def _write_lsfg_flag(self) -> None:
        if self.safe or not os.path.isdir(os.path.dirname(self.paths.client)):
            return
        try:
            wrapper.set_lsfg(self.paths, self._lsfg_wanted(), self._lsfg.kind, self._lsfg.stamp)
        except OSError as exc:
            self.log.error("Could not write the frame generation flag: %s", exc)

    def ensure_lsfg_profile(self) -> None:
        """Puts the plugin's profile in LSFG-VK's list, where its settings are changed."""
        try:
            lsfg.ensure_profile(self.paths)
        except OSError as exc:
            self.log.error("Could not add the frame generation profile: %s", exc)

    # -- changes from outside ---------------------------------------------

    def add_listener(self, listener: Callable[[Dict[str, Any]], None]) -> None:
        """`listener(status)` is called after something changed that the panel did not ask for."""
        self._listeners.append(listener)

    def _changed(self) -> None:
        status = self.status()
        for listener in self._listeners:
            try:
                listener(status)
            except Exception as exc:  # a broken listener must not break the controller
                self.log.error("Status listener failed: %s", exc)

    def check_missed_stream(self) -> None:
        """A stream started before the wrapper was in place gets nothing from the plugin until it is restarted."""
        if not self.safe and not self.streaming and self.find_unapplied():
            self.missed_stream = True

    def on_stream_launched(self) -> None:
        """The streaming client was just started: if it runs without the plugin, say so at once (the panel, and
        its toast, would otherwise only learn of it when the panel is opened). The files frame generation relies on
        are looked at again, so that the next stream knows if they changed during this one's start."""
        self.refresh_lsfg()
        with self._lock:
            was_missed = self.missed_stream
            self.check_missed_stream()
            if self.missed_stream and not was_missed:
                self._changed()

    def panel_status(self) -> Dict[str, Any]:
        """The status for a panel that has just been opened."""
        if not self.desktop():
            self.refresh_lsfg()
            self.check_missed_stream()
        return self.status()

    def on_missed_stream_ended(self) -> None:
        self.missed_stream = False
        self._changed()

    def maintain(self) -> None:
        """Called when the files the wrapper relies on changed and stayed quiet: Steam may have restored its
        own client. Puts the wrapper back, unless Steam keeps undoing it."""
        if self.desktop():
            with self._lock:
                self._restore_client()  # one left over from Game Mode
                self._wrapped_before = False
            self._changed()
            return
        self.refresh_lsfg()
        with self._lock:
            if not self._closed:  # not after the plugin has put everything back
                self._maintain_locked()
        self._changed()

    def _maintain_locked(self) -> None:
        enabled = self.settings.get("hdr_enabled")
        if not self.safe and not self._gave_up and self.steam_running() and wrapper.needs_attention(self.paths, enabled, self._lsfg_wanted(), self._upscale_wanted()):
            if self._steam_restored_original() and self._too_many_restores():
                self._give_up()
            else:
                previous = self.error
                self.apply_hdr(enabled)
                if self.error is None and previous is None:
                    self.log.info("Reinstalled the streaming client wrapper")
                self.check_missed_stream()

    def on_steam_exited(self) -> None:
        """A Steam client process ended (Steam is restarting or shutting down): put the original client back,
        so that Steam's size check at its next start passes and it does not repair the file and restart."""
        with self._lock:
            self._on_steam_exited_locked()

    def _on_steam_exited_locked(self) -> None:
        # A problem of this Steam session, such as a stream in Desktop Mode without gamescope, says nothing about the next.
        self.look_error = self.paper_white_error = None
        try:
            if wrapper.restore(self.paths):
                self.log.info("Steam ended; restored the original streaming client")
        except OSError as exc:
            self.log.error("Could not restore the streaming client: %s", exc)
        self._wrapped_before = False  # our own restore is not Steam repairing the file
        self._clean = wrapper.is_elf(self.paths.client)  # the next Steam starts with the original in place
        self._changed()

    def settle_seconds(self) -> float:
        """How long to wait before putting the wrapper in (see SETTLE_CLEAN_SECONDS)."""
        return SETTLE_CLEAN_SECONDS if self._clean else SETTLE_UNSURE_SECONDS

    def _steam_restored_original(self) -> bool:
        """True when the original client is back after we had wrapped it: Steam repaired it. Counts it."""
        if not (self._wrapped_before and wrapper.is_elf(self.paths.client)):
            return False
        now = self._clock()
        self._restores.append(now)
        while self._restores and now - self._restores[0] > RESTORE_WINDOW_SECONDS:
            self._restores.popleft()
        return True

    def _too_many_restores(self) -> bool:
        return len(self._restores) >= MAX_RESTORES

    def _give_up(self) -> None:
        self._gave_up = True
        self.error = info_for("wrapper_unstable")
        self.log.error(
            "Steam restored its streaming client %d times within %d seconds; not installing the wrapper again "
            "until HDR Streaming is switched or the plugin is reloaded",
            len(self._restores),
            int(RESTORE_WINDOW_SECONDS),
        )

    def _retry_wrapper(self) -> None:
        self._gave_up = False
        self._restores.clear()

    # -- the color table (contrast, gamma, saturation) ----------------------

    def _look(self) -> look.Look:
        return look.Look(
            self.settings.get("saturation"),
            self.settings.get("contrast"),
            self.settings.get("gamma"),
            self.settings.get("paper_white"),
            self._brightness_gain(),
            streaminfo.display_peak(self.paths.drm_dir) or look.DEFAULT_PEAK_NITS,
        )

    def _brightness_gain(self) -> int:
        """Content brightness now relative to what the stream started with, in percent. The stream is drawn with
        the paper white it started with; the rest of a change comes from the color table."""
        if not self.streaming or not self._stream_paper_white:
            return 100
        return max(1, min(1000, round(self.settings.get("paper_white") * 100 / self._stream_paper_white)))

    def _apply_look_setting(self) -> None:
        """A color option (or the paper white they are centered on) changed: use it now, or get it ready."""
        self.look_error = None
        if self.streaming:
            self.apply_picture()
        elif not self._look().is_neutral:
            try:
                path = look.ensure_lut(self.paths.luts_dir, self._look())  # build it now, not at connect time
                look.prune(self.paths.luts_dir, path)
            except OSError as exc:
                self.look_error = info_for("lut_failed", str(exc))
                self.log.error("Could not create the color table: %s", exc)

    def on_streaming_changed(self, streaming: bool) -> None:
        with self._lock:
            return self._on_streaming_changed_locked(streaming)

    def _on_streaming_changed_locked(self, streaming: bool) -> None:
        """Called when a stream starts or ends."""
        self.streaming = streaming
        self._apply_input_block()
        if streaming:
            self.missed_stream = False  # a stream with the plugin has started, so the one without it is over
        self.log.info("Streaming %s", "started" if streaming else "ended")
        # A game with a profile of its own brings its color settings for as long as it is streamed.
        self.settings.use_game(self.find_appid() if streaming else None)
        if streaming:
            self._stream_paper_white = self._started_paper_white()
            self._restore_preemptive_upscale()  # before a visualization, which turns it off
            self.apply_picture()
            self._apply_render_size()
        else:
            self._viewer_open = self._other_app = False
            self._forget_started_paper_white()
            self._restore_render_size()
            self._remove_look()
            self._clear_visualization()
            self._visualization = "off"  # it was chosen for this stream only
            self.look_error = None  # it was about this stream; the next one tries again
        self._changed()

    def _started_paper_white(self) -> int:
        """The paper white the running stream is drawn with: the global value at its start (see apply_paper_white).
        It is kept in a file, because a stream can outlast the plugin (a restart or an update of Decky)."""
        pid = self.find_pid()
        if pid is not None and self.paths.stream_white:
            try:
                with open(self.paths.stream_white, "r", encoding="ascii") as handle:
                    saved_pid, nits = (int(part) for part in handle.read().split())
                if saved_pid == pid and nits > 0:
                    return nits
            except (OSError, ValueError):
                pass
        nits = self.settings.get_global("paper_white")
        if pid is not None and self.paths.stream_white:
            try:
                os.makedirs(os.path.dirname(self.paths.stream_white), exist_ok=True)
                with open(self.paths.stream_white, "w", encoding="ascii") as handle:
                    handle.write("%d %d\n" % (pid, nits))
            except OSError as exc:
                self.log.error("Could not remember the stream's brightness: %s", exc)
        return nits

    def _forget_started_paper_white(self) -> None:
        try:
            if self.paths.stream_white:
                os.remove(self.paths.stream_white)
        except OSError:
            pass

    def _apply_render_size(self) -> None:
        """The client draws the stream at the display's size and scales it up itself, which leaves nothing for
        gamescope's scaler (FSR, NIS, the quick menu's scaling mode and filter). When Steam's resolution limit
        is not the display's size, the stream is shown at that size and gamescope scales it, up or down, as it does
        a local game.

        Only for a stream that the wrapper started on the second X screen: on the first one, Steam's interface
        would shrink with it."""
        if not self._upscale_wanted() or not os.path.isfile(self.paths.stream_screen):
            return
        try:
            limit = clientconfig.read_resolution_limit(os.path.dirname(os.path.dirname(self.paths.client)))
            screen = self.gs.screen_size(self.paths.gamescope_env)
            if limit and screen and tuple(limit) != tuple(screen):
                self.gs.set_game_resolution(limit[0], limit[1], self.paths.gamescope_env)
                self._scaled_from = screen
                self._render_size = tuple(limit)
                self.log.info("Showing the stream at %dx%d on a %dx%d display", limit[0], limit[1], screen[0], screen[1])
        except (gamescope.GamescopeError, OSError) as exc:
            self.log.error("Could not set the stream's resolution: %s", exc)

    def on_client_log_changed(self) -> None:
        """The limit only caps the video: a host whose screen has another shape sends a smaller one (2560x1600
        under a limit of 3840x2160, for example), which the client would draw with bars at the sides, and gamescope
        would add bars above and below. So the stream is shown at the size of the video once the client says it."""
        with self._lock:
            if not self.streaming or not self._scaled_from:
                return
            size = streaminfo.parse_client_log(streaminfo.read_tail(self.paths.client_log))["size"]
            if not size:
                return
            width, height = (int(part) for part in size.split("x"))
            if width <= 0 or height <= 0 or (width, height) == self._render_size:
                return
            try:
                self.gs.set_game_resolution(width, height, self.paths.gamescope_env)
                self._render_size = (width, height)
                self.log.info("The video is %dx%d: showing the stream at that size", width, height)
            except gamescope.GamescopeError as exc:
                self.log.error("Could not set the stream's resolution: %s", exc)

    def _restore_render_size(self) -> None:
        """Gives the second X screen its size back, so that a game started on it later is not left with ours."""
        if not self._scaled_from:
            return
        try:
            # The display's size now: it may have been plugged in or out during the stream.
            screen = self.gs.screen_size(self.paths.gamescope_env) or self._scaled_from
            self.gs.set_game_resolution(screen[0], screen[1], self.paths.gamescope_env)
        except gamescope.GamescopeError as exc:
            self.log.error("Could not restore the screen size: %s", exc)
        self._scaled_from = self._render_size = None

    def _upscale_wanted(self) -> bool:
        return bool(self.settings.get("hdr_enabled")) and bool(self.settings.get("upscale_enabled"))

    def _write_upscale_flag(self) -> None:
        if self.safe or not os.path.isdir(os.path.dirname(self.paths.client)):
            return
        try:
            wrapper.set_upscale(self.paths, self._upscale_wanted())
        except OSError as exc:
            self.log.error("Could not write the upscaling flag: %s", exc)

    def apply_picture(self) -> None:
        """Puts the color adjustment and the chosen visualization on the stream's picture. The color table does the
        adjustment, except while a visualization is shown: its effect does it then, to judge the adjusted picture.
        Never both, which would apply it twice."""
        self.look_error = None
        if self._viewer_open or self._other_app:
            self._remove_look()
            self._clear_visualization()
        elif self._visualization == "off":
            self._clear_visualization()
            self.apply_look()
        else:
            self._remove_look()
            self._apply_visualization()

    def apply_look(self) -> None:
        current = self._look()
        try:
            if current.is_neutral:
                self._remove_look()
                return
            lut = look.ensure_lut(self.paths.luts_dir, current)
            self.gs.set_look(lut, self.paths.gamescope_env)
            self._look_applied = True
            look.prune(self.paths.luts_dir, lut)
        except gamescope.GamescopeError as exc:
            self.look_error = exc.info()
            self.log.error("Color adjustment problem: %s", exc)
        except OSError as exc:
            self.look_error = info_for("lut_failed", str(exc))
            self.log.error("Could not create the color table: %s", exc)

    def _remove_look(self) -> None:
        if not self._look_applied:
            return
        try:
            self.gs.clear_look(self.paths.gamescope_env)
        except gamescope.GamescopeError as exc:
            self.log.error("Could not clear the color table: %s", exc)
        self._look_applied = False

    def _clear_stale_look(self) -> None:
        """Remove a LUT left behind by a previous run of this plugin (for example after a crash)."""
        try:
            current = self.gs.get_look(self.paths.gamescope_env)
        except gamescope.GamescopeError:
            return  # gamescope is not reachable, so there is nothing to clean
        if current and current.startswith(self.paths.luts_dir):
            try:
                self.gs.clear_look(self.paths.gamescope_env)
                self.log.info("Cleared a color table left by a previous run")
            except gamescope.GamescopeError as exc:
                self.log.error("Could not clear the old color table: %s", exc)

    def _clear_stale_visualization(self) -> None:
        """Remove an effect left behind by a previous run of this plugin."""
        try:
            if self.gs.clear_stale_visualization(self.paths.gamescope_env):
                self.log.info("Cleared an effect left by a previous run")
        except gamescope.GamescopeError as exc:
            self.log.info("No effect of a previous run could be cleared: %s", exc)

    def _restore_preemptive_upscale(self) -> None:
        try:
            self.gs.restore_preemptive_upscale(self.paths.gamescope_env)
        except gamescope.GamescopeError as exc:
            self.log.info("Pre-emptive upscaling could not be turned on: %s", exc)

    # -- stream information ------------------------------------------------

    def stream_info(self) -> Dict[str, Any]:
        """The values of the Analysis Tools rows. The stream's own values are only given while one runs,
        as the logs they come from still hold the previous stream afterwards."""
        info: Dict[str, Any] = {"host_gamut": None, "colorspace": None, "codec": None, "size": None, "peak": None}
        if self.streaming:
            info.update(streaminfo.parse_client_log(streaminfo.read_tail(self.paths.client_log)))
            info["host_gamut"] = streaminfo.read_host_gamut(self.paths.host_gamut)
            if info["colorspace"] == "HDR10":
                info["peak"] = self._stream_peak()
        info["visualization"] = self._visualization
        return info

    def set_visualization(self, mode: str) -> Dict[str, Any]:
        with self._lock:
            return self._set_visualization_locked(mode)

    def _set_visualization_locked(self, mode: str) -> Dict[str, Any]:
        """Chooses the HDR visualization. Like the color adjustment it belongs to the stream: it is drawn only
        while one runs, so that local games are not touched. It is not saved: it ends with the stream, or with the plugin."""
        if mode in gamescope.VISUALIZATIONS:
            self._visualization = mode
            if self.streaming:
                self.apply_picture()
        return self.stream_info()

    def _apply_visualization(self) -> None:
        current = self._look()
        values = None if current.is_neutral else look.uniforms(current)
        self._visualization_set = True  # even when it fails part of the way
        try:
            self.gs.set_visualization(self._visualization, self.paths.gamescope_env, values=values)
        except gamescope.GamescopeError as exc:
            self.look_error = exc.info()
            self.log.error("Could not change the HDR visualization: %s", exc)

    def _clear_visualization(self) -> None:
        """Takes off what this plugin put on the screen; anything it did not turn on is left alone."""
        if not self._visualization_set:
            return
        try:
            self.gs.set_visualization("off", self.paths.gamescope_env)
        except gamescope.GamescopeError as exc:
            self.log.error("Could not turn the HDR visualization off: %s", exc)
        self._visualization_set = False

    def _stream_peak(self) -> Optional[float]:
        """The logged peak is that of the paper white the stream started with; a change made since then is
        applied on the client, so the peak moves with it."""
        start = self._stream_paper_white or self.settings.get("paper_white")
        peak = streaminfo.parse_peak(streaminfo.read_tail(self.paths.console_log), start)
        return None if peak is None else peak * self.settings.get("paper_white") / start

    def status(self) -> Dict[str, Any]:
        wrapper_state = wrapper.status(self.paths)
        hdr_enabled = bool(self.settings.get("hdr_enabled"))
        # HDR is being requested right now: a stream is running and everything needed for the
        # request is in place. (The host can still decide to send SDR, for example because of its settings.)
        hdr_active = (
            self.streaming
            and hdr_enabled
            and self.error is None
            and wrapper_state["wrapped"]
            and wrapper_state["enabled"]
            and wrapper_state["shim_installed"]
        )
        return {
            "hdr_enabled": hdr_enabled,
            "hdr_active": hdr_active,
            "lsfg_enabled": bool(self.settings.get("lsfg_enabled")),
            "upscale_enabled": bool(self.settings.get("upscale_enabled")),
            "lsfg_available": self._lsfg.reason == lsfg.READY,
            "lsfg_state": self._lsfg.reason,
            "saturation": self.settings.get("saturation"),
            "contrast": self.settings.get("contrast"),
            "gamma": self.settings.get("gamma"),
            "paper_white": self.settings.get("paper_white"),
            "game": {"appid": self.settings.game} if self.streaming and self.settings.game else None,
            "game_profile": self.streaming and self.settings.has_profile(),
            "wrapper": wrapper_state,
            # Two separate things, which the panel combines (see src/view.ts): whether the plugin is in place...
            "plugin": "safe" if self.safe else "error" if self.error else "ready" if wrapper_state["wrapped"] else "starting",
            # ...and whether a stream runs, with the plugin ("applied") or without it ("missed").
            "stream": "applied" if self.streaming else "missed" if self.missed_stream else "none",
            "demo": os.path.isfile(self.paths.demo),
            "desktop": self.desktop(),
            "overlay_hotkey": self.settings.overlay_hotkey,
            "error": self.error,
            "look_error": self.look_error,
            "paper_white_error": self.paper_white_error,
        }
