import os

from streamhdr.controller import Controller
from streamhdr.events import parse_appid, parse_event_appid, parse_start_event
from streamhdr.settings import Settings

from .test_controller import FakeGamescope
from .test_wrapper import WrapperTestCase


class GameProfileTests(WrapperTestCase):
    def make(self):
        self.gs = FakeGamescope()
        controller = Controller(self.paths, Settings(os.path.join(self.tmp, "settings.json")), gamescope_api=self.gs)
        controller.find_appid = lambda: self.appid
        self.appid = "10"
        return controller

    def paper_white_file(self):
        with open(self.paths.paper_white) as handle:
            return handle.read().strip()

    def test_the_game_is_read_from_the_clients_arguments(self):
        self.assertEqual(parse_appid(b"streaming_client\0--gameid\x0010\0--appid\x0010\0"), "10")
        self.assertIsNone(parse_appid(b"streaming_client\0--appid\x000\0"))
        self.assertIsNone(parse_appid(b"streaming_client\0--server\0x\0"))

    def test_the_wrappers_line_names_the_game(self):
        self.assertEqual((parse_start_event("start 12 10\n"), parse_event_appid("start 12 10\n")), (12, "10"))
        self.assertEqual((parse_start_event("start 12\n"), parse_event_appid("start 12\n")), (12, None))
        self.assertEqual((parse_start_event("start 12 \n"), parse_event_appid("start 12 0\n")), (12, None))

    def test_a_profile_starts_from_the_global_values_and_goes_away_again(self):
        controller = self.make()
        controller.set_option("saturation", 120)
        controller.on_streaming_changed(True)
        self.assertEqual(controller.status()["game"], {"appid": "10"})
        self.assertFalse(controller.status()["game_profile"])
        self.assertEqual(controller.set_game_profile(True)["saturation"], 120)
        self.assertEqual(controller.set_option("saturation", 150)["saturation"], 150)
        status = controller.set_game_profile(False)
        self.assertEqual((status["saturation"], status["game_profile"]), (120, False))

    def test_a_profile_applies_to_its_game_only_and_is_kept(self):
        controller = self.make()
        controller.on_streaming_changed(True)
        controller.set_game_profile(True)
        controller.set_option("saturation", 150)
        controller.on_streaming_changed(False)
        self.assertEqual(controller.status()["saturation"], 100)
        self.assertIsNone(controller.status()["game"])
        self.appid = "20"
        controller.on_streaming_changed(True)
        self.assertEqual(controller.status()["saturation"], 100)
        controller.on_streaming_changed(False)
        self.appid = "10"
        again = self.make()  # a restart of the plugin keeps the profile
        again.on_streaming_changed(True)
        self.assertEqual((again.status()["saturation"], again.status()["game_profile"]), (150, True))

    def test_the_stream_is_drawn_with_the_global_brightness_and_the_table_does_the_rest(self):
        controller = self.make()
        controller.on_streaming_changed(True)
        controller.set_game_profile(True)
        controller.set_option("paper_white", 300)
        self.assertEqual(self.paper_white_file(), "200")
        self.assertIn("_b150", self.gs.look)
        controller.on_streaming_changed(False)
        controller.on_streaming_changed(True)  # the profile is there from the start of the next stream
        self.assertIn("_b150", self.gs.look)

    def test_reset_touches_only_what_is_shown(self):
        controller = self.make()
        controller.set_option("saturation", 120)
        controller.on_streaming_changed(True)
        controller.set_game_profile(True)
        controller.set_option("saturation", 150)
        self.assertEqual(controller.reset_settings()["saturation"], 100)
        self.assertEqual(controller.set_game_profile(False)["saturation"], 120)
        controller.set_game_profile(True)
        controller.on_streaming_changed(False)
        controller.reset_settings()  # outside a stream: the global values, the profiles stay
        controller.on_streaming_changed(True)
        self.assertEqual(controller.status()["saturation"], 120)

    def test_no_profile_without_a_stream_or_a_game(self):
        controller = self.make()
        self.assertFalse(controller.set_game_profile(True)["game_profile"])
        self.appid = None
        controller.on_streaming_changed(True)
        status = controller.set_game_profile(True)
        self.assertEqual((status["game"], status["game_profile"]), (None, False))
