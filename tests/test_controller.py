import dataclasses
import json
import os
import time
import threading
import unittest

from streamhdr import gamescope, look, options, wrapper
from streamhdr.controller import SETTLE_CLEAN_SECONDS, SETTLE_UNSURE_SECONDS, Controller
from streamhdr.settings import Settings

from . import lsfg_env
from .test_wrapper import ELF_V1, WrapperTestCase


class SettingsTests(WrapperTestCase):
    def path(self):
        return os.path.join(self.tmp, "settings", "settings.json")

    def test_defaults_when_file_is_missing(self):
        self.assertTrue(Settings(self.path()).get("hdr_enabled"))

    def test_color_values_saved_by_an_older_version_are_converted(self):
        os.makedirs(os.path.dirname(self.path()), exist_ok=True)
        with open(self.path(), "w", encoding="utf-8") as handle:
            json.dump({"contrast": 110, "gamma": 85, "saturation": 135, "games": {"7": {"contrast": 200, "gamma": 120, "saturation": 0}}}, handle)
        settings = Settings(self.path())
        values = lambda s: (s.get("contrast"), s.get("gamma"), s.get("saturation"))
        self.assertEqual(values(settings), (55, 61, 68))
        settings.use_game("7")
        self.assertEqual(values(settings), (100, 37, 0))
        settings.set("contrast", 45)
        again = Settings(self.path())
        self.assertEqual(values(again), (55, 61, 68))  # converted once, not again
        again.use_game("7")
        self.assertEqual(values(again), (45, 37, 0))

    def test_values_persist(self):
        Settings(self.path()).set("hdr_enabled", False)
        self.assertFalse(Settings(self.path()).get("hdr_enabled"))

    def test_damaged_file_falls_back_to_defaults(self):
        os.makedirs(os.path.dirname(self.path()))
        with open(self.path(), "w") as handle:
            handle.write("{not json")
        self.assertTrue(Settings(self.path()).get("hdr_enabled"))

    def test_wrong_type_is_ignored(self):
        os.makedirs(os.path.dirname(self.path()))
        with open(self.path(), "w") as handle:
            json.dump({"hdr_enabled": "yes"}, handle)
        self.assertTrue(Settings(self.path()).get("hdr_enabled"))

    def test_unknown_key_is_rejected(self):
        with self.assertRaises(KeyError):
            Settings(self.path()).set("nope", 1)


class YoungSteamTests(WrapperTestCase):
    def test_a_change_right_after_steam_starts_does_not_install_the_wrapper(self):
        controller = Controller(self.paths, Settings(os.path.join(self.tmp, "settings.json")), gamescope_api=FakeGamescope())
        controller.steam_wait = lambda: 20.0
        lsfg_env.build(self.paths, "v2")
        controller.set_option("lsfg_enabled", True)
        self.assertFalse(wrapper.is_wrapper(self.paths.client))
        self.assertTrue(os.path.isfile(self.paths.lsfg_flag))
        self.assertEqual(controller.status()["plugin"], "starting")
        controller.steam_wait = lambda: 0.0
        controller.maintain()
        self.assertTrue(wrapper.is_wrapper(self.paths.client))
        self.assertEqual(controller.status()["plugin"], "ready")


class DesktopModeTests(WrapperTestCase):
    def test_nothing_is_installed_or_changed_and_a_wrapper_is_taken_out(self):
        gs = FakeGamescope()
        controller = Controller(self.paths, Settings(os.path.join(self.tmp, "settings.json")), gamescope_api=gs)
        wrapper.install(self.paths)
        controller.desktop = lambda: True
        controller.start()
        self.assertFalse(wrapper.is_wrapper(self.paths.client))
        controller.maintain()
        status = controller.set_option("paper_white", 300)
        self.assertFalse(wrapper.is_wrapper(self.paths.client))
        self.assertEqual((status["desktop"], status["paper_white"]), (True, 200))
        self.assertEqual(gs.calls, [])


class OverlayInputTests(WrapperTestCase):
    def test_input_is_blocked_only_for_a_scaled_stream_behind_the_interface(self):
        controller = Controller(self.paths, Settings(os.path.join(self.tmp, "settings.json")), gamescope_api=FakeGamescope())
        flag = self.paths.input_block
        controller.streaming = True
        os.makedirs(os.path.dirname(flag), exist_ok=True)
        controller.set_overlay_open(True)  # on Steam's own screen: nothing to do
        self.assertFalse(os.path.exists(flag))
        with open(self.paths.stream_screen, "w") as handle:
            handle.write("1")
        controller.set_overlay_open(True)
        with open(flag) as handle:
            self.assertEqual(int(handle.read()), os.getpid())
        controller.set_overlay_open(False)
        self.assertFalse(os.path.exists(flag))


class OverlayHotkeyTests(WrapperTestCase):
    def test_the_button_is_saved_and_survives_a_reset_and_a_restart(self):
        path = os.path.join(self.tmp, "settings.json")
        controller = Controller(self.paths, Settings(path), gamescope_api=FakeGamescope())
        controller.set_overlay_hotkey("start")
        controller.set_overlay_hotkey("nonsense")
        controller.reset_settings()
        self.assertEqual(controller.status()["overlay_hotkey"], "start")
        self.assertEqual(Settings(path).overlay_hotkey, "start")


class FrameGenerationTests(WrapperTestCase):
    """Frame generation stays off while it is not known to work, whatever the switch says."""

    def make(self):
        controller = Controller(self.paths, Settings(os.path.join(self.tmp, "settings.json")), gamescope_api=FakeGamescope())
        controller.start()
        return controller

    def test_unavailable_means_off_with_the_reason(self):
        controller = self.make()
        status = controller.set_option("lsfg_enabled", True)
        self.assertEqual((status["lsfg_enabled"], status["lsfg_available"], status["lsfg_state"]), (True, False, "lsfg_missing"))
        self.assertFalse(os.path.exists(self.paths.lsfg_flag))

    def test_the_wrong_branch_keeps_it_off_and_the_right_one_turns_it_on(self):
        lsfg_env.build(self.paths, "v2", branch="beta")
        controller = self.make()
        status = controller.set_option("lsfg_enabled", True)
        self.assertEqual(status["lsfg_state"], "ls_branch")
        self.assertFalse(os.path.exists(self.paths.lsfg_flag))
        lsfg_env.build(self.paths, "v2")  # the user switched to the lsfg-vk branch
        status = controller.panel_status()
        self.assertEqual((status["lsfg_available"], status["lsfg_state"]), (True, "ready"))
        self.assertTrue(os.path.isfile(self.paths.lsfg_flag))
        self.assertTrue(self.read(self.paths.lsfg_flag).startswith(b"v2\n"))

    def test_files_that_change_turn_it_off_at_once(self):
        lsfg_env.build(self.paths, "v2")
        controller = self.make()
        controller.set_option("lsfg_enabled", True)
        self.assertTrue(os.path.isfile(self.paths.lsfg_flag))
        lsfg_env.build(self.paths, "v2", flags="1026")  # Lossless Scaling starts an update
        controller.maintain()
        self.assertFalse(os.path.exists(self.paths.lsfg_flag))
        self.assertEqual(controller.status()["lsfg_state"], "ls_updating")

    def test_the_switch_keeps_its_value_while_unavailable(self):
        controller = self.make()
        controller.set_option("lsfg_enabled", True)
        lsfg_env.build(self.paths, "v2")
        controller.panel_status()
        self.assertTrue(os.path.isfile(self.paths.lsfg_flag))

    def test_it_is_not_looked_at_during_a_stream(self):
        lsfg_env.build(self.paths, "v2")
        controller = self.make()
        controller.set_option("lsfg_enabled", True)
        controller.streaming = True
        lsfg_env.build(self.paths, "v2", branch="beta")
        controller.refresh_lsfg()
        self.assertEqual(controller.status()["lsfg_state"], "ready")


class DemoTests(WrapperTestCase):
    def test_the_demo_file_only_changes_what_is_reported(self):
        controller = Controller(self.paths, Settings(os.path.join(self.tmp, "settings.json")), gamescope_api=FakeGamescope())
        before = controller.status()
        self.assertFalse(before["demo"])
        os.makedirs(self.paths.data_dir, exist_ok=True)
        open(self.paths.demo, "w").close()
        self.assertEqual(controller.status(), dict(before, demo=True))


class MissedStreamTests(WrapperTestCase):
    """A stream that started before the wrapper was in place."""

    def make(self):
        return Controller(self.paths, Settings(os.path.join(self.tmp, "settings.json")), gamescope_api=FakeGamescope())

    def test_noticed_when_the_panel_opens_and_when_the_wrapper_goes_in(self):
        controller = self.make()
        controller.find_unapplied = lambda: True
        status = controller.panel_status()
        self.assertEqual((status["plugin"], status["stream"]), ("starting", "missed"))
        seen = []
        controller.add_listener(seen.append)
        controller.maintain()
        self.assertEqual((seen[-1]["plugin"], seen[-1]["stream"]), ("ready", "missed"))  # still without the plugin
        controller.on_missed_stream_ended()
        self.assertEqual(seen[-1]["stream"], "none")

    def test_a_launch_without_the_plugin_is_told_to_the_panel_at_once(self):
        controller = self.make()
        seen = []
        controller.add_listener(seen.append)
        controller.find_unapplied = lambda: True
        controller.on_stream_launched()
        self.assertEqual(seen[-1]["stream"], "missed")
        count = len(seen)
        controller.on_stream_launched()  # already known: nothing new to tell
        self.assertEqual(len(seen), count)

    def test_a_launch_with_the_plugin_tells_nothing(self):
        controller = self.make()
        seen = []
        controller.add_listener(seen.append)
        controller.on_stream_launched()
        self.assertEqual(seen, [])

    def test_nothing_to_notice_without_such_a_stream(self):
        controller = self.make()
        controller.maintain()
        self.assertEqual(controller.panel_status()["stream"], "none")

    def test_a_stream_with_the_plugin_replaces_the_missed_one(self):
        controller = self.make()
        controller.find_unapplied = lambda: True
        controller.check_missed_stream()
        controller.on_streaming_changed(True)
        self.assertEqual(controller.status()["stream"], "applied")
        controller.on_streaming_changed(False)
        self.assertEqual(controller.status()["stream"], "none")


class FakeGamescope:
    """Records calls instead of talking to gamescope."""

    def __init__(self):
        self.restored = 0
        self.look = None
        self.calls = []
        self.fail = False
        self.screen = None  # no display size known: the stream's resolution is left alone

    def set_look(self, path, env_file):
        self.calls.append(("set", path))
        if self.fail:
            raise gamescope.GamescopeError("env_missing", "no gamescope")
        self.look = path

    def clear_look(self, env_file):
        self.calls.append(("clear", None))
        if self.fail:
            raise gamescope.GamescopeError("env_missing", "no gamescope")
        self.look = None

    def get_look(self, env_file):
        if self.fail:
            raise gamescope.GamescopeError("env_missing", "no gamescope")
        return self.look

    def remove_effects(self):
        self.calls.append(("remove_effects",))

    def set_visualization(self, mode, env_file, values=None):
        if self.fail:
            raise gamescope.GamescopeError("env_missing", "no gamescope")
        self.calls.append(("visualization", mode))
        self.visualization = mode
        self.values = values

    def restore_preemptive_upscale(self, env_file):
        if self.fail:
            raise gamescope.GamescopeError("env_missing", "no gamescope")
        self.restored += 1

    def clear_stale_visualization(self, env_file):
        if self.fail:
            raise gamescope.GamescopeError("env_missing", "no gamescope")
        return False

    def screen_size(self, env_file):
        return self.screen

    def set_game_resolution(self, width, height, env_file):
        self.calls.append(("resolution", (width, height)))


class StreamInfoTests(WrapperTestCase):
    def make(self):
        client_log = os.path.join(self.tmp, "client.log")
        console_log = os.path.join(self.tmp, "console.log")
        with open(client_log, "w") as handle:
            handle.write("x - Created vulkan renderer on x11 using the HDR10 colorspace\n")
        with open(console_log, "w") as handle:
            handle.write("appid(streaming_client.real)\n mastering luminance: min 0 nits, max 735 nits\n")
        paths = dataclasses.replace(self.paths, client_log=client_log, console_log=console_log)
        self.gs = FakeGamescope()
        return Controller(paths, Settings(os.path.join(self.tmp, "settings.json")), gamescope_api=self.gs)

    def test_stream_values_only_while_streaming(self):
        controller = self.make()
        idle = controller.stream_info()
        self.assertEqual((idle["colorspace"], idle["peak"], idle["host_gamut"], idle["visualization"]), (None, None, None, "off"))
        controller.streaming = True
        os.makedirs(os.path.dirname(controller.paths.host_gamut), exist_ok=True)
        with open(controller.paths.host_gamut, "w") as handle:
            handle.write("BT.2020 HDR\n")
        info = controller.stream_info()
        self.assertEqual((info["colorspace"], info["peak"], info["host_gamut"]), ("HDR10", 735.0, "BT.2020 HDR"))

    def test_peak_follows_a_paper_white_changed_during_the_stream(self):
        controller = self.make()
        controller.on_streaming_changed(True)  # started with 200
        controller.set_option("paper_white", 300)
        self.assertEqual(controller.stream_info()["peak"], 735.0 * 300 / 200)

    def test_a_stream_that_outlasts_the_plugin_keeps_its_starting_brightness(self):
        first = self.make()
        first.find_pid = lambda: 4321
        first.on_streaming_changed(True)  # started with 200
        first.set_option("paper_white", 300)
        second = self.make()  # the plugin reloaded during the stream
        second.find_pid = lambda: 4321
        second.on_streaming_changed(True)
        self.assertEqual(second.stream_info()["peak"], first.stream_info()["peak"])

    def test_a_color_problem_does_not_outlive_the_stream_or_steam(self):
        controller = self.make()
        for end in (lambda: controller.on_streaming_changed(False), controller.on_steam_exited):
            controller.look_error = {"code": "env_missing"}
            end()
            self.assertIsNone(controller.status()["look_error"])

    def test_visualization_is_drawn_only_while_streaming(self):
        controller = self.make()
        self.assertEqual(controller.set_visualization("heatmap")["visualization"], "heatmap")
        self.assertNotIn("visualization", [call[0] for call in self.gs.calls])  # no stream: the screen is untouched
        controller.on_streaming_changed(True)
        self.assertEqual(self.gs.visualization, "heatmap")
        controller.on_streaming_changed(False)
        self.assertEqual(self.gs.visualization, "off")
        self.assertEqual(controller.stream_info()["visualization"], "off")  # the choice ends with the stream
        controller.on_streaming_changed(True)
        self.assertEqual(self.gs.visualization, "off")

    def test_visualization_is_turned_off_when_the_plugin_unloads(self):
        controller = self.make()
        controller.on_streaming_changed(True)
        controller.set_visualization("heatmap")
        controller.stop()
        self.assertEqual(self.gs.visualization, "off")

    def test_visualization_not_turned_on_here_is_left_alone(self):
        controller = self.make()
        controller.set_visualization("nonsense")
        controller.stop()
        self.assertNotIn("visualization", [call[0] for call in self.gs.calls])

    def test_visualization_shows_only_what_was_chosen_here(self):
        controller = self.make()
        self.gs.visualization = "heatmap"  # turned on by someone else, e.g. Steam's developer menu
        self.assertEqual(controller.stream_info()["visualization"], "off")
        self.assertEqual(controller.set_visualization("analysis")["visualization"], "analysis")



class ControllerTests(WrapperTestCase):
    def make(self):
        settings = Settings(os.path.join(self.tmp, "settings", "settings.json"))
        self.gs = FakeGamescope()
        return Controller(self.paths, settings, gamescope_api=self.gs)

    def test_enabling_installs_wrapper_and_sets_flag(self):
        controller = self.make()
        status = controller.set_option("hdr_enabled", True)
        self.assertTrue(status["hdr_enabled"])
        self.assertTrue(status["wrapper"]["wrapped"])
        self.assertTrue(status["wrapper"]["enabled"])
        self.assertIsNone(status["error"])

    def test_disabling_removes_flag_but_keeps_wrapper(self):
        controller = self.make()
        controller.set_option("hdr_enabled", True)
        status = controller.set_option("hdr_enabled", False)
        self.assertFalse(status["hdr_enabled"])
        self.assertFalse(status["wrapper"]["enabled"])
        self.assertTrue(status["wrapper"]["wrapped"])

    def test_start_applies_saved_setting(self):
        self.make().set_option("hdr_enabled", True)
        wrapper.restore(self.paths)
        wrapper.set_enabled(self.paths, False)
        controller = self.make()
        controller.start()
        controller.maintain()
        self.assertTrue(controller.status()["wrapper"]["wrapped"])
        self.assertTrue(controller.status()["wrapper"]["enabled"])

    def test_start_does_not_touch_the_streaming_client(self):
        wrapper.restore(self.paths)
        controller = self.make()
        controller.start()
        self.assertFalse(controller.status()["wrapper"]["wrapped"])
        self.assertTrue(wrapper.is_enabled(self.paths))  # only the flag is brought in line
        self.assertIsNone(controller.status()["error"])

    def test_start_with_default_settings_installs_the_wrapper_at_the_first_check(self):
        controller = self.make()
        controller.start()
        controller.maintain()
        self.assertTrue(controller.status()["wrapper"]["wrapped"])

    def test_start_with_hdr_off_still_installs_the_wrapper_but_without_the_flag(self):
        controller = self.make()
        controller.settings.set("hdr_enabled", False)
        controller.start()
        controller.maintain()
        status = controller.status()
        self.assertTrue(status["wrapper"]["wrapped"])
        self.assertFalse(status["wrapper"]["enabled"])
        self.assertFalse(os.path.exists(self.paths.flag))

    def test_problem_is_reported_and_flag_cleared(self):
        os.remove(self.paths.client)
        controller = self.make()
        status = controller.set_option("hdr_enabled", True)
        self.assertEqual(status["error"], {"code": "client_not_found", "detail": None})
        self.assertFalse(status["wrapper"]["enabled"])

    def test_stop_restores_original(self):
        controller = self.make()
        controller.set_option("hdr_enabled", True)
        controller.stop()
        with open(self.paths.client, "rb") as handle:
            self.assertEqual(handle.read(), ELF_V1)

    def test_uninstall_cleans_up(self):
        controller = self.make()
        controller.set_option("hdr_enabled", True)
        controller.set_option("saturation", 75)
        controller.uninstall()
        self.assertFalse(os.path.exists(self.paths.shim))
        self.assertFalse(os.path.exists(self.paths.flag))
        self.assertFalse(os.path.exists(self.paths.data_dir))


class UpscaleTests(WrapperTestCase):
    def make(self):
        settings = Settings(os.path.join(self.tmp, "settings", "settings.json"))
        self.gs = FakeGamescope()
        self.gs.screen = (3840, 2160)
        steam_root = os.path.dirname(os.path.dirname(self.paths.client))
        folder = os.path.join(steam_root, "userdata", "1", "config")
        os.makedirs(folder)
        with open(os.path.join(folder, "localconfig.vdf"), "w") as handle:
            handle.write('"streaming_v2"\n{\n\t"ClientConfig"\t\t"%s"\n}\n' % bytes(b"\x08\x03\x10\x80\x14\x18\xa0\x0b").hex())  # 2560x1440
        return Controller(self.paths, settings, gamescope_api=self.gs)

    def start_stream(self, controller, second_screen=True):
        """What the wrapper leaves behind when it starts a stream, then the plugin hearing of it."""
        if second_screen:
            os.makedirs(controller.paths.data_dir, exist_ok=True)
            with open(controller.paths.stream_screen, "w") as handle:
                handle.write("1\n")
        controller.on_streaming_changed(True)

    def test_the_stream_is_scaled_up_by_default(self):
        controller = self.make()
        self.start_stream(controller)
        self.assertIn(("resolution", (2560, 1440)), self.gs.calls)

    def test_nothing_is_changed_with_upscaling_off(self):
        controller = self.make()
        controller.set_option("upscale_enabled", False)
        self.start_stream(controller)
        self.assertNotIn(("resolution", (2560, 1440)), self.gs.calls)

    def test_a_stream_on_steams_own_screen_is_left_alone(self):
        controller = self.make()
        self.start_stream(controller, second_screen=False)
        self.assertNotIn(("resolution", (2560, 1440)), self.gs.calls)

    def test_a_stream_larger_than_the_display_is_scaled_down_by_gamescope(self):
        controller = self.make()
        self.gs.screen = (1920, 1200)
        self.start_stream(controller)
        self.assertIn(("resolution", (2560, 1440)), self.gs.calls)

    def test_a_stream_of_the_displays_size_is_left_alone(self):
        controller = self.make()
        self.gs.screen = (2560, 1440)
        self.start_stream(controller)
        self.assertNotIn(("resolution", (2560, 1440)), self.gs.calls)

    def write_client_log(self, controller, text):
        controller.paths = dataclasses.replace(controller.paths, client_log=os.path.join(self.tmp, "client.log"))
        with open(controller.paths.client_log, "w") as handle:
            handle.write(text)
        controller.on_client_log_changed()

    def resolutions(self):
        return [call[1] for call in self.gs.calls if call[0] == "resolution"]

    def test_the_stream_takes_the_size_of_a_video_of_another_shape(self):
        controller = self.make()
        self.gs.screen = (1920, 1200)
        self.start_stream(controller)
        line = "x - Video size: 2304x1440, output size: 2560x1440, overlay size: 2560x1440\n"
        self.write_client_log(controller, line)
        self.write_client_log(controller, line)  # the same size is set once
        self.assertEqual(self.resolutions(), [(2560, 1440), (2304, 1440)])
        controller.on_streaming_changed(False)
        self.assertEqual(self.resolutions()[-1], (1920, 1200))

    def test_the_video_size_is_ignored_when_the_stream_is_not_scaled(self):
        controller = self.make()
        self.start_stream(controller, second_screen=False)
        self.write_client_log(controller, "x - Video size: 2304x1440, output size: 2560x1440\n")
        self.assertEqual(self.resolutions(), [])

    def test_the_screen_gets_its_size_back_after_the_stream(self):
        controller = self.make()
        self.start_stream(controller)
        controller.on_streaming_changed(False)
        self.assertEqual([call for call in self.gs.calls if call[0] == "resolution"][-1], ("resolution", (3840, 2160)))

    def test_the_wrapper_is_told_whether_to_scale(self):
        controller = self.make()
        controller.start()
        self.assertTrue(os.path.isfile(controller.paths.upscale_flag))
        controller.set_option("upscale_enabled", False)
        self.assertFalse(os.path.isfile(controller.paths.upscale_flag))

    def test_the_switch_cannot_change_during_a_stream(self):
        controller = self.make()
        controller.on_streaming_changed(True)
        self.assertTrue(controller.set_option("upscale_enabled", False)["upscale_enabled"])


class SaturationTests(WrapperTestCase):
    def make(self):
        settings = Settings(os.path.join(self.tmp, "settings", "settings.json"))
        self.gs = FakeGamescope()
        return Controller(self.paths, settings, gamescope_api=self.gs)

    def lut(self, setting):
        return os.path.join(self.paths.luts_dir, look.lut_filename(look.Look(setting, 50, 50, options.DEFAULTS["paper_white"], 100)))

    def test_value_is_snapped_stored_and_lut_prepared(self):
        controller = self.make()
        status = controller.set_option("saturation", 75)
        self.assertEqual(status["saturation"], 75)
        self.assertTrue(os.path.isfile(self.lut(75)))
        self.assertEqual(Settings(os.path.join(self.tmp, "settings", "settings.json")).get("saturation"), 75)

    def test_many_changes_at_once_leave_the_last_one_applied(self):
        """A slider held down sends requests from several threads at once."""
        controller = self.make()
        controller.on_streaming_changed(True)
        inside = []
        most = [0]
        original = self.gs.set_look

        def slow_set_look(path, env_file):
            inside.append(1)
            most[0] = max(most[0], len(inside))
            time.sleep(0.002)
            original(path, env_file)
            inside.pop()

        self.gs.set_look = slow_set_look
        threads = [threading.Thread(target=controller.set_option, args=("saturation", 55 + 3 * step)) for step in range(15)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(most[0], 1)  # one request at a time
        saved = controller.settings.get("saturation")
        self.assertEqual(self.gs.look, self.lut(saved))  # what gamescope has is what was saved last
        self.assertTrue(os.path.isfile(self.gs.look))

    def test_nothing_is_applied_while_not_streaming(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        self.assertEqual(self.gs.calls, [])

    def test_stream_start_applies_and_end_clears(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        controller.on_streaming_changed(True)
        self.assertEqual(self.gs.look, self.lut(75))
        controller.on_streaming_changed(False)
        self.assertIsNone(self.gs.look)

    def test_changing_value_during_stream_applies_immediately(self):
        controller = self.make()
        controller.on_streaming_changed(True)
        controller.set_option("saturation", 68)
        self.assertEqual(self.gs.look, self.lut(68))
        controller.set_option("saturation", 88)
        self.assertEqual(self.gs.look, self.lut(88))

    def test_default_value_clears_the_atom(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        controller.on_streaming_changed(True)
        controller.set_option("saturation", 50)
        self.assertIsNone(self.gs.look)
        self.assertFalse(os.path.exists(self.lut(50)))

    def test_default_value_never_touches_gamescope_when_nothing_was_set(self):
        controller = self.make()
        controller.on_streaming_changed(True)
        controller.on_streaming_changed(False)
        self.assertEqual(self.gs.calls, [])

    def test_gamescope_problem_is_reported(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        self.gs.fail = True
        controller.on_streaming_changed(True)
        self.assertEqual(controller.status()["look_error"], {"code": "env_missing", "detail": None})

    def test_a_visualization_takes_the_adjustment_over_from_the_table(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        controller.on_streaming_changed(True)
        controller.set_visualization("heatmap")
        self.assertIsNone(self.gs.look)  # never both
        self.assertEqual(self.gs.values["streamhdr_saturation"], 1.5)
        controller.set_option("saturation", 80)
        self.assertIsNone(self.gs.look)
        self.assertEqual(self.gs.values["streamhdr_saturation"], 1.6)
        controller.set_visualization("off")
        self.assertEqual(self.gs.look, self.lut(80))
        self.assertEqual(self.gs.calls[-2:], [("visualization", "off"), ("set", self.lut(80))])

    def test_preemptive_upscaling_is_turned_back_on_at_the_start_of_the_plugin_and_of_a_stream(self):
        controller = self.make()
        controller.start()
        self.assertEqual(self.gs.restored, 1)
        controller.on_streaming_changed(True)
        self.assertEqual(self.gs.restored, 2)

    def test_stop_clears_the_atom(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        controller.on_streaming_changed(True)
        controller.stop()
        self.assertIsNone(self.gs.look)

    def test_start_clears_a_leftover_atom_from_this_plugin_only(self):
        controller = self.make()
        self.gs.look = self.lut(75)
        controller.start()
        self.assertIsNone(self.gs.look)
        controller = self.make()
        self.gs.look = "/home/user/own.cube"
        controller.start()
        self.assertEqual(self.gs.look, "/home/user/own.cube")

    def test_start_without_gamescope_is_fine(self):
        controller = self.make()
        self.gs.fail = True
        controller.start()


class HdrActiveTests(WrapperTestCase):
    def make(self):
        settings = Settings(os.path.join(self.tmp, "settings", "settings.json"))
        return Controller(self.paths, settings, gamescope_api=FakeGamescope())

    def test_not_active_without_a_stream(self):
        controller = self.make()
        self.assertFalse(controller.set_option("hdr_enabled", True)["hdr_active"])

    def test_active_while_streaming_with_hdr_on(self):
        controller = self.make()
        controller.set_option("hdr_enabled", True)
        controller.on_streaming_changed(True)
        self.assertTrue(controller.status()["hdr_active"])
        controller.on_streaming_changed(False)
        self.assertFalse(controller.status()["hdr_active"])

    def test_not_active_while_streaming_with_hdr_off(self):
        controller = self.make()
        controller.on_streaming_changed(True)
        self.assertFalse(controller.status()["hdr_active"])
        self.assertEqual(controller.status()["stream"], "applied")

    def test_not_active_when_the_wrapper_could_not_be_installed(self):
        os.remove(self.paths.client)
        controller = self.make()
        controller.set_option("hdr_enabled", True)
        controller.on_streaming_changed(True)
        self.assertFalse(controller.status()["hdr_active"])


class MaintainTests(WrapperTestCase):
    def make(self):
        settings = Settings(os.path.join(self.tmp, "settings", "settings.json"))
        self.gs = FakeGamescope()
        return Controller(self.paths, settings, gamescope_api=self.gs)

    def test_reinstalls_wrapper_after_steam_restores_original(self):
        controller = self.make()
        controller.set_option("hdr_enabled", True)
        self.write_client(b"\x7fELF-steam-update")
        controller.maintain()
        self.assertTrue(controller.status()["wrapper"]["wrapped"])
        with open(self.paths.real, "rb") as handle:
            self.assertEqual(handle.read(), b"\x7fELF-steam-update")

    def test_repairs_the_wrapper_even_when_hdr_is_off(self):
        controller = self.make()
        controller.settings.set("hdr_enabled", False)
        controller.maintain()
        status = controller.status()
        self.assertTrue(status["wrapper"]["wrapped"])
        self.assertFalse(status["wrapper"]["enabled"])

    def test_recovers_after_steam_was_not_yet_started(self):
        os.remove(self.paths.client)
        controller = self.make()
        controller.set_option("hdr_enabled", True)
        self.assertIsNotNone(controller.status()["error"])
        self.write_client(b"\x7fELF-late")
        controller.maintain()
        self.assertIsNone(controller.status()["error"])
        self.assertTrue(controller.status()["wrapper"]["enabled"])

    def make_with_clock(self):
        self.now = 1000.0
        settings = Settings(os.path.join(self.tmp, "settings", "settings.json"))
        self.gs = FakeGamescope()
        return Controller(self.paths, settings, gamescope_api=self.gs, clock=lambda: self.now)

    def steam_restores(self, controller):
        """Steam puts its original client back and the files then go quiet: the plugin checks."""
        self.write_client(b"\x7fELF-steam-update")
        controller.maintain()

    def test_stops_reinstalling_when_steam_keeps_restoring_the_client(self):
        controller = self.make_with_clock()
        controller.set_option("hdr_enabled", True)
        for _ in range(2):
            self.steam_restores(controller)
            self.assertTrue(controller.status()["wrapper"]["wrapped"])
            self.now += 25
        self.steam_restores(controller)  # the third time within ten minutes
        status = controller.status()
        self.assertFalse(status["wrapper"]["wrapped"])
        self.assertEqual(status["error"]["code"], "wrapper_unstable")
        # Later checks leave it alone instead of fighting on.
        self.now += 25
        controller.maintain()
        self.assertFalse(controller.status()["wrapper"]["wrapped"])

    def test_restores_far_apart_are_not_a_fight(self):
        controller = self.make_with_clock()
        controller.set_option("hdr_enabled", True)
        for _ in range(5):
            self.steam_restores(controller)
            self.assertTrue(controller.status()["wrapper"]["wrapped"])
            self.assertIsNone(controller.status()["error"])
            self.now += 700  # Steam updates now and then; that is normal

    def test_switching_hdr_streaming_tries_again_after_giving_up(self):
        controller = self.make_with_clock()
        controller.set_option("hdr_enabled", True)
        for _ in range(3):
            self.steam_restores(controller)
            self.now += 25
        self.assertEqual(controller.status()["error"]["code"], "wrapper_unstable")
        controller.set_option("hdr_enabled", False)
        controller.set_option("hdr_enabled", True)
        status = controller.status()
        self.assertIsNone(status["error"])
        self.assertTrue(status["wrapper"]["wrapped"])

    def test_the_first_install_after_start_does_not_count_as_a_restore(self):
        controller = self.make_with_clock()
        wrapper.restore(self.paths)
        controller.start()
        for _ in range(2):
            controller.maintain()
            self.write_client(b"\x7fELF-steam-update")
            self.now += 25
        controller.maintain()
        self.assertIsNone(controller.status()["error"])
        self.assertTrue(controller.status()["wrapper"]["wrapped"])

    def test_steam_ending_puts_the_original_back_and_the_next_install_is_not_a_restore(self):
        controller = self.make_with_clock()
        controller.set_option("hdr_enabled", True)
        self.assertTrue(controller.status()["wrapper"]["wrapped"])
        controller.on_steam_exited()
        self.assertFalse(controller.status()["wrapper"]["wrapped"])
        self.assertTrue(wrapper.is_elf(self.paths.client))
        for _ in range(4):  # Steam restarts again and again, but the plugin keeps clear of its repairs
            controller.maintain()
            self.assertTrue(controller.status()["wrapper"]["wrapped"])
            controller.on_steam_exited()
            self.now += 25
        self.assertIsNone(controller.status()["error"])

    def test_a_short_wait_when_the_original_was_in_place_at_start(self):
        wrapper.restore(self.paths)
        controller = self.make()
        controller.start()
        self.assertEqual(controller.settle_seconds(), SETTLE_CLEAN_SECONDS)

    def test_a_long_wait_when_the_wrapper_was_left_behind(self):
        wrapper.install(self.paths)
        controller = self.make()
        controller.start()
        self.assertEqual(controller.settle_seconds(), SETTLE_UNSURE_SECONDS)
        controller.on_steam_exited()  # the original is back before the next Steam starts
        self.assertEqual(controller.settle_seconds(), SETTLE_CLEAN_SECONDS)

    def test_the_wrapper_waits_for_steam_to_run(self):
        controller = self.make_with_clock()
        controller.steam_running = lambda: False
        controller.start()
        controller.maintain()
        self.assertFalse(controller.status()["wrapper"]["wrapped"])
        controller.steam_running = lambda: True
        controller.maintain()
        self.assertTrue(controller.status()["wrapper"]["wrapped"])

    def test_leaves_a_correct_color_table_alone(self):
        controller = self.make()
        controller.set_option("saturation", 75)
        controller.on_streaming_changed(True)
        self.gs.calls.clear()
        controller.maintain()
        self.assertEqual(self.gs.calls, [])


if __name__ == "__main__":
    unittest.main()
