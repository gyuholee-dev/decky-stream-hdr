import asyncio
import os
import shutil
import tempfile
import unittest

from streamhdr import safemode, wrapper
from streamhdr.controller import Controller
from streamhdr.settings import Settings

from .test_controller import FakeGamescope
from .test_wrapper import WrapperTestCase


class DeviceTests(unittest.TestCase):
    def test_the_input_devices_are_the_candidates(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        os.makedirs(os.path.join(root, "input", "by-id"))
        for name in ("event1", "event22", "mouse0"):
            open(os.path.join(root, "input", name), "w").close()
        self.assertEqual(
            safemode.find_sources(root), [os.path.join(root, "input", "event1"), os.path.join(root, "input", "event22")]
        )


class WatcherTests(unittest.TestCase):
    """The watcher reads a pipe that stands in for a keyboard; `down` stands in for the key's state."""

    def run_watcher(self, script, hold=0.05, limit=5.0, rescan=0.5):
        async def main():
            loop = asyncio.get_running_loop()
            read_end, write_end = os.pipe()
            os.set_blocking(read_end, False)
            fired = []
            down = [False]
            watcher = safemode.KeyWatcher(
                loop,
                lambda: fired.append(True),
                find=lambda: ["keyboard"],
                opener=lambda path: os.dup(read_end),
                state_of=lambda fd: down[0],
                hold=hold,
                rescan=rescan,
                limit=limit,
            )
            watcher.start()

            async def key(pressed, wait=0.01):
                down[0] = pressed
                os.write(write_end, b"event")
                await asyncio.sleep(wait)

            try:
                await script(watcher, key, down)
                return bool(fired), watcher.running
            finally:
                watcher.stop()
                os.close(read_end)
                os.close(write_end)

        return asyncio.run(main())

    def test_holding_long_enough_fires_once_and_stops(self):
        async def script(watcher, key, down):
            await key(True, 0.1)

        self.assertEqual(self.run_watcher(script), (True, False))

    def test_a_short_press_does_not_fire(self):
        async def script(watcher, key, down):
            await key(True)
            await key(False, 0.1)

        self.assertEqual(self.run_watcher(script), (False, True))

    def test_a_key_held_without_any_event_is_seen_at_the_next_look(self):
        async def script(watcher, key, down):
            down[0] = True  # held on a device that another program has grabbed
            await asyncio.sleep(0.15)

        self.assertEqual(self.run_watcher(script, rescan=0.02), (True, False))

    def test_finish_lets_a_hold_that_has_begun_complete(self):
        async def script(watcher, key, down):
            await key(True)
            watcher.finish()
            await asyncio.sleep(0.1)

        self.assertEqual(self.run_watcher(script), (True, False))

    def test_finish_stops_when_nothing_is_held(self):
        async def script(watcher, key, down):
            watcher.finish()

        self.assertEqual(self.run_watcher(script), (False, False))

    def test_watching_ends_by_itself(self):
        async def script(watcher, key, down):
            await asyncio.sleep(0.1)

        self.assertEqual(self.run_watcher(script, limit=0.03), (False, False))


class SafeModeTests(WrapperTestCase):
    def make(self):
        return Controller(self.paths, Settings(os.path.join(self.tmp, "settings.json")), gamescope_api=FakeGamescope())

    def test_the_original_client_comes_back_and_stays(self):
        controller = self.make()
        controller.start()
        controller.maintain()
        self.assertTrue(wrapper.is_wrapper(self.paths.client))
        controller.enter_safe_mode()
        self.assertTrue(wrapper.is_elf(self.paths.client))
        self.assertEqual(controller.status()["plugin"], "safe")
        controller.maintain()
        controller.set_option("hdr_enabled", True)
        controller.reset_settings()
        self.assertTrue(wrapper.is_elf(self.paths.client))

    def test_it_lasts_over_a_restart_until_the_user_ends_it(self):
        self.make().enter_safe_mode()
        controller = self.make()  # the backend loads again
        controller.start()
        controller.maintain()
        self.assertTrue(wrapper.is_elf(self.paths.client))
        self.assertEqual(controller.exit_safe_mode()["plugin"], "starting")
        controller.maintain()
        self.assertTrue(wrapper.is_wrapper(self.paths.client))
        self.assertEqual(controller.status()["plugin"], "ready")


if __name__ == "__main__":
    unittest.main()
