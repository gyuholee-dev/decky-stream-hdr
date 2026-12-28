import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
import pwd
import sys

import decky

# Backend modules live in py_modules/, which Decky adds to the import path.
# Keep them independent of the decky module so they can be unit tested anywhere.
sys.path.insert(0, os.path.join(decky.DECKY_PLUGIN_DIR, "py_modules"))

from streamhdr import gamescope, safemode  # noqa: E402
from streamhdr.controller import Controller  # noqa: E402
from streamhdr.events import Events, desktop_mode  # noqa: E402
from streamhdr.paths import Paths  # noqa: E402
from streamhdr.settings import Settings  # noqa: E402


class Plugin:
    controller: Controller
    events: "Events | None" = None
    watcher: "safemode.KeyWatcher | None" = None
    _option_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="streamhdr-option")

    async def _main(self):
        uid = pwd.getpwnam(decky.DECKY_USER).pw_uid
        paths = Paths.for_user(decky.DECKY_USER_HOME, decky.DECKY_PLUGIN_DIR, uid)
        settings = Settings(os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json"))
        self.controller = Controller(paths, settings, decky.logger)
        self.controller.desktop = lambda: desktop_mode(paths.proc_root)
        decky.logger.info("StreamHDR backend loaded (user=%s)", decky.DECKY_USER)

        loop = self._loop = asyncio.get_running_loop()

        # The controller reports changes from worker threads; the panel hears about them as an event.
        def publish(status):
            asyncio.run_coroutine_threadsafe(decky.emit("status", status), loop)

        self.controller.add_listener(publish)
        # Volume Up held while the wrapper is not in yet puts the plugin in safe mode.
        self.watcher = safemode.KeyWatcher(loop, lambda: react(self._enter_safe_mode), decky.logger)
        self.controller.add_listener(lambda status: loop.call_soon_threadsafe(self._follow, status["plugin"]))
        await loop.run_in_executor(None, self.controller.start)

        # File and process work is blocking, so every reaction runs off the event loop.
        def react(function, *args, executor=None):
            async def run():
                try:
                    await loop.run_in_executor(executor, function, *args)
                except Exception as exc:  # keep reacting to later events whatever happens
                    decky.logger.error("Handling an event failed: %s", exc)

            loop.create_task(run())

        self.events = Events(
            paths,
            loop,
            on_streaming=lambda streaming: react(self.controller.on_streaming_changed, streaming),
            on_files_changed=lambda: react(self.controller.maintain),
            on_steam_exit=lambda: (self.watcher.start(), react(self.controller.on_steam_exited)),
            delay=self.controller.settle_seconds,
            on_unapplied_end=lambda: react(self.controller.on_missed_stream_ended),
            on_stream_launch=lambda: react(self.controller.on_stream_launched),
            on_client_log=lambda: react(self.controller.on_client_log_changed),
            screen_spy=lambda: gamescope.watch_screen(paths.gamescope_env),
            # In the order the changes happened: what comes up may be gone right after.
            on_screen=lambda viewer, other_app: react(self.controller.set_screen, viewer, other_app, executor=self._option_executor),
            logger=decky.logger,
        )
        self.controller.steam_running = self.events.steam_running
        self.controller.steam_wait = self.events.seconds_to_wait
        self.controller.find_unapplied = self.events.watch_unapplied_stream
        self.controller.find_appid = self.events.stream_appid
        self.controller.find_pid = self.events.stream_pid
        if not self.controller.safe:  # in safe mode nothing is watched either
            self._begin()
            if not self.controller.desktop():
                self.watcher.start()

    def _begin(self):
        self.events.start()
        # The wrapper is installed by the first check, once the files have been quiet for a while.
        self.events.request_check()

    def _follow(self, plugin_state):
        if plugin_state != "starting" and self.watcher:
            self.watcher.finish()  # the wrapper is in (or will not go in)

    def _enter_safe_mode(self):
        """Runs in a worker thread (see react)."""
        if self.controller.desktop():
            return
        self._loop.call_soon_threadsafe(self.events.stop)
        self.controller.enter_safe_mode()

    async def report_safe_toast(self, how: str, seconds: int):
        decky.logger.info("Safe mode toast shown (%s, %s s after the screen code loaded)", how, seconds)

    async def exit_safe_mode(self):
        was_safe = self.controller.safe
        status = await asyncio.get_running_loop().run_in_executor(None, self.controller.exit_safe_mode)
        if was_safe and not self.controller.safe and self.events:
            self._begin()
        return status

    async def _unload(self):
        decky.logger.info("StreamHDR backend unloading")
        if self.watcher:
            self.watcher.stop()
            self.watcher = None
        if self.events:
            self.events.stop()
            self.events = None
        await asyncio.get_running_loop().run_in_executor(None, self.controller.stop)

    async def _uninstall(self):
        decky.logger.info("StreamHDR uninstalling")
        await asyncio.get_running_loop().run_in_executor(None, self.controller.uninstall)

    async def get_status(self):
        return await asyncio.get_running_loop().run_in_executor(None, self.controller.panel_status)

    async def set_option(self, name: str, value):
        # One thread, in the order the requests arrived: a slider held down sends many, and the last one must win.
        return await asyncio.get_running_loop().run_in_executor(self._option_executor, self.controller.set_option, name, value)

    async def set_overlay_hotkey(self, value: str):
        await asyncio.get_running_loop().run_in_executor(self._option_executor, self.controller.set_overlay_hotkey, value)

    async def set_overlay_open(self, open: bool):
        await asyncio.get_running_loop().run_in_executor(self._option_executor, self.controller.set_overlay_open, open)

    async def set_game_profile(self, enabled: bool):
        return await asyncio.get_running_loop().run_in_executor(self._option_executor, self.controller.set_game_profile, enabled)

    async def get_stream_info(self):
        # Behind the changes still queued: the peak read here follows the content brightness just asked for.
        return await asyncio.get_running_loop().run_in_executor(self._option_executor, self.controller.stream_info)

    async def set_visualization(self, mode: str):
        return await asyncio.get_running_loop().run_in_executor(None, self.controller.set_visualization, mode)

    async def reset_settings(self):
        return await asyncio.get_running_loop().run_in_executor(None, self.controller.reset_settings)
