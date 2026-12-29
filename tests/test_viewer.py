"""The color adjustment is lifted while CaptureHDR shows an HDR screenshot, or another game is in front."""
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
        controller.set_screen(True, False)
        self.assertIsNone(self.gs.look)
        controller.set_option("saturation", 80)  # a change while it is shown waits
        self.assertIsNone(self.gs.look)
        controller.set_screen(False, False)
        self.assertEqual(self.gs.look, self.lut(80))

    def test_already_shown_when_the_stream_starts(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        controller.set_screen(True, False)
        controller.on_streaming_changed(True)
        self.assertIsNone(self.gs.look)

    def test_nothing_is_set_outside_a_stream_and_the_end_forgets_it(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        controller.set_screen(True, False)
        controller.set_screen(False, False)
        self.assertEqual(self.gs.calls, [])
        controller.set_screen(True, False)
        controller.on_streaming_changed(True)
        controller.on_streaming_changed(False)
        controller.on_streaming_changed(True)
        self.assertEqual(self.gs.look, self.lut(75))


    def test_lifted_for_another_game_until_both_are_gone(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        controller.on_streaming_changed(True)
        controller.set_screen(False, True)
        self.assertIsNone(self.gs.look)
        controller.set_screen(True, True)
        controller.set_screen(True, False)
        self.assertIsNone(self.gs.look)
        controller.set_screen(False, False)
        self.assertEqual(self.gs.look, self.lut(75))

    def test_visualization_is_lifted_and_back_after(self):
        controller = self.make()
        controller.on_streaming_changed(True)
        controller.set_visualization("analysis")
        for viewer, other_app in ((True, False), (False, True)):
            controller.set_screen(viewer, other_app)
            self.assertEqual(self.gs.visualization, "off")
            controller.set_visualization("heatmap")  # chosen while lifted: it waits
            self.assertEqual(self.gs.visualization, "off")
            controller.set_screen(False, False)
            self.assertEqual(self.gs.visualization, "heatmap")

    def test_visualization_waits_when_the_viewer_is_shown_at_the_start(self):
        controller = self.make()
        controller.set_visualization("analysis")
        controller.set_screen(True, False)
        controller.on_streaming_changed(True)
        self.assertNotIn("visualization", [call[0] for call in self.gs.calls])
        controller.set_screen(False, False)
        self.assertEqual(self.gs.visualization, "analysis")


# What the device showed with a local game started over a stream.
WINDOWS = "GAMESCOPE_FOCUSABLE_WINDOWS(CARDINAL) = 31457333, 769, 52248, 48234497, 3280350, 56091, 6291503, 2909400, 55617"
GAME_IN_FRONT = "GAMESCOPE_FOCUSED_APP_GFX(CARDINAL) = 3280350"


class ScreenTests(unittest.TestCase):
    def screen(self, *lines):
        return dict(gamescope.parse_property(line) for line in lines)

    def test_parse(self):
        self.assertTrue(gamescope.viewer_shown(self.screen("CAPTUREHDR_HDR_VIEW(CARDINAL) = 1")))
        self.assertFalse(gamescope.viewer_shown(self.screen("CAPTUREHDR_HDR_VIEW(CARDINAL) = 0")))
        self.assertFalse(gamescope.viewer_shown(self.screen("CAPTUREHDR_HDR_VIEW:  not found.")))

    def test_other_app_in_front(self):
        front = "GAMESCOPE_FOCUSED_APP_GFX(CARDINAL) = %d"
        self.assertTrue(gamescope.other_app_in_front(self.screen(WINDOWS, GAME_IN_FRONT), 55617))
        for app in (2909400, 769, 0):  # the stream itself, Steam's interface, nothing
            self.assertFalse(gamescope.other_app_in_front(self.screen(WINDOWS, front % app), 55617), app)
        # Without the stream's window nothing is said.
        self.assertFalse(gamescope.other_app_in_front(self.screen(WINDOWS, GAME_IN_FRONT), 1))
        self.assertFalse(gamescope.other_app_in_front(self.screen(GAME_IN_FRONT), 55617))

    def test_changes_are_reported_and_the_process_is_ended(self):
        view = "CAPTUREHDR_HDR_VIEW(CARDINAL) = 1"
        script = (
            "import sys,time\n"
            "for line in %r:\n"
            "    print(line, flush=True); time.sleep(0.05)\n"
        ) % ([WINDOWS, GAME_IN_FRONT, view],)

        async def run(forever):
            seen = []
            watcher = events.Events.__new__(events.Events)
            watcher._loop = asyncio.get_running_loop()
            watcher._screen_process = None
            watcher._tracked_pid = 55617
            watcher._on_screen = lambda *state: seen.append(state)
            started = []

            def spy():
                code = script + ("time.sleep(60)\n" if forever else "")
                started.append(subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, bufsize=0))
                return started[0]

            watcher._screen_spy = spy
            watcher._watch_screen(True)
            await asyncio.sleep(1.0)
            watcher._watch_screen(False)
            self.assertIsNotNone(started[0].returncode)
            return seen

        expected = [(False, False), (False, True), (True, True)]
        self.assertEqual(asyncio.run(run(True)), expected)
        # An xprop that ends by itself leaves nothing counted as shown.
        self.assertEqual(asyncio.run(run(False)), expected + [(False, False)])


if __name__ == "__main__":
    unittest.main()
