"""The color adjustment is lifted while CaptureHDR shows an HDR screenshot."""
import asyncio
import os
import subprocess
import sys
import unittest

from streamhdr import events, gamescope, look, options
from streamhdr.controller import Controller
from streamhdr.settings import Settings
from tests.test_controller import FakeGamescope, WrapperTestCase


class ViewerLookTests(WrapperTestCase):
    def make(self):
        self.gs = FakeGamescope()
        return Controller(self.paths, Settings(os.path.join(self.tmp, "settings.json")), gamescope_api=self.gs)

    def lut(self, setting):
        return os.path.join(self.paths.luts_dir, look.lut_filename(look.Look(setting, 50, 50, options.DEFAULTS["paper_white"], 100)))

    def test_lifted_while_shown_and_back_after(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        controller.on_streaming_changed(True)
        controller.set_viewer_open(True)
        self.assertIsNone(self.gs.look)
        controller.set_option("saturation", 80)  # a change while it is shown waits
        self.assertIsNone(self.gs.look)
        controller.set_viewer_open(False)
        self.assertEqual(self.gs.look, self.lut(80))

    def test_already_shown_when_the_stream_starts(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        controller.set_viewer_open(True)
        controller.on_streaming_changed(True)
        self.assertIsNone(self.gs.look)

    def test_nothing_is_set_outside_a_stream_and_the_end_forgets_it(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        controller.set_viewer_open(True)
        controller.set_viewer_open(False)
        self.assertEqual(self.gs.calls, [])
        controller.set_viewer_open(True)
        controller.on_streaming_changed(True)
        controller.on_streaming_changed(False)
        controller.on_streaming_changed(True)
        self.assertEqual(self.gs.look, self.lut(75))


class ViewSpyTests(unittest.TestCase):
    def test_parse(self):
        self.assertTrue(gamescope.parse_view("CAPTUREHDR_HDR_VIEW(CARDINAL) = 1"))
        self.assertFalse(gamescope.parse_view("CAPTUREHDR_HDR_VIEW(CARDINAL) = 0"))
        self.assertFalse(gamescope.parse_view("CAPTUREHDR_HDR_VIEW:  not found."))

    def test_lines_are_reported_and_the_process_is_ended(self):
        script = (
            "import sys,time\n"
            "for line in ('X:  not found.', 'X(CARDINAL) = 1', 'X:  not found.', 'X(CARDINAL) = 1'):\n"
            "    print(line, flush=True); time.sleep(0.05)\n"
        )

        async def run(forever):
            seen = []
            watcher = events.Events.__new__(events.Events)
            watcher._loop = asyncio.get_running_loop()
            watcher._view_process = None
            watcher._on_view = seen.append
            started = []

            def spy():
                code = script + ("time.sleep(60)\n" if forever else "")
                started.append(subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, bufsize=0))
                return started[0]

            watcher._view_spy = spy
            watcher._watch_view(True)
            await asyncio.sleep(1.0)
            watcher._watch_view(False)
            self.assertIsNotNone(started[0].returncode)
            return seen

        self.assertEqual(asyncio.run(run(True)), [False, True, False, True])
        # An xprop that ends by itself leaves the viewer counted as closed.
        self.assertEqual(asyncio.run(run(False)), [False, True, False, True, False])


if __name__ == "__main__":
    unittest.main()
