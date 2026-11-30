import os
import tempfile
import unittest

from streamhdr import gamescope, streaminfo

CLIENT = """
Mon - Created vulkan renderer on x11 using the sRGB colorspace
Mon - Video size: 1920x1200, output size: 1920x1200, overlay size: 1920x1200
Mon - Recreating renderer for HDR output
Mon - Created vulkan renderer on x11 using the HDR10 colorspace
Mon - Pyrowave Vulkan decoding
Mon - Video size: 1920x1080, output size: 1920x1200, overlay size: 1920x1200
"""


def peak(value):
    return "[t]  mastering luminance: min 0 nits, max %s nits\n" % value


START = "[t] Init: Installing breakpad exception handler for appid(streaming_client.real)/version(1.0)\n"


class ClientLogTest(unittest.TestCase):
    def test_latest_values_win(self):
        self.assertEqual(
            streaminfo.parse_client_log(CLIENT), {"colorspace": "HDR10", "size": "1920x1080", "codec": "PyroWave"}
        )

    def test_hardware_decoding(self):
        self.assertEqual(streaminfo.parse_client_log("x - VAAPI Vulkan hardware decoding")["codec"], "VAAPI")

    def test_nothing_known(self):
        self.assertEqual(streaminfo.parse_client_log(""), {"colorspace": None, "size": None, "codec": None})


class PeakTest(unittest.TestCase):
    def test_stream_value_after_the_clients_own(self):
        text = START + peak(250) + peak(250) + peak("735.294")
        self.assertEqual(streaminfo.parse_peak(text, 250), 735.294)

    def test_unknown_until_the_stream_value_arrives(self):
        self.assertIsNone(streaminfo.parse_peak(START + peak(250), 250))

    def test_earlier_streams_and_other_windows_are_ignored(self):
        text = START + peak(700) + peak(47792) + START + peak(250)
        self.assertIsNone(streaminfo.parse_peak(text, 250))

    def test_no_stream_start_in_the_text(self):
        self.assertIsNone(streaminfo.parse_peak(peak(700), 250))


class TailTest(unittest.TestCase):
    def test_reads_only_the_end_and_survives_a_missing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "log")
            with open(path, "w") as handle:
                handle.write("0123456789")
            self.assertEqual(streaminfo.read_tail(path, 4), "6789")
            self.assertEqual(streaminfo.read_tail(path + ".missing"), "")


class AtomTest(unittest.TestCase):
    def test_gain_is_a_float_in_a_cardinal(self):
        class Result:
            returncode = 0
            stderr = ""
            stdout = "GAMESCOPE_HDR_INPUT_GAIN(CARDINAL) = 1077936128\n"

        with tempfile.TemporaryDirectory() as folder:
            env = os.path.join(folder, "env")
            with open(env, "w") as handle:
                handle.write("DISPLAY=:0\n")
            self.assertEqual(gamescope.get_hdr_input_gain(env, run=lambda *a, **k: Result()), 3.0)
            Result.stdout = "GAMESCOPE_HDR_INPUT_GAIN:  not found.\n"
            self.assertIsNone(gamescope.get_hdr_input_gain(env, run=lambda *a, **k: Result()))

    def test_visualization_properties(self):
        calls = []
        state = {"effect": "", "heatmap": "0"}

        class Result:
            returncode = 0
            stderr = ""

            def __init__(self, stdout=""):
                self.stdout = stdout

        def run(command, **_):
            args = command[2:]
            calls.append(args)
            if args == [gamescope.EFFECT_ATOM]:
                return Result('%s(UTF8_STRING) = "%s"\n' % (gamescope.EFFECT_ATOM, state["effect"]))
            if args == [gamescope.HEATMAP_ATOM]:
                return Result("%s(CARDINAL) = %s\n" % (gamescope.HEATMAP_ATOM, state["heatmap"]))
            return Result()

        with tempfile.TemporaryDirectory() as folder:
            env = os.path.join(folder, "env")
            with open(env, "w") as handle:
                handle.write("DISPLAY=:0\n")
            gamescope.set_visualization("analysis", env, run=run)
            self.assertEqual(calls[-1][-1], gamescope.ANALYSIS_EFFECT)
            state["effect"] = gamescope.ANALYSIS_EFFECT
            self.assertEqual(gamescope.get_visualization(env, run=run), "analysis")
            state["effect"] = ""
            for mode, number in (("heatmap", 3), ("heatmap_extended", 1), ("heatmap_classic", 2)):
                gamescope.set_visualization(mode, env, run=run)
                self.assertEqual(calls[-1][-1], str(number))
                state["heatmap"] = str(number)
                self.assertEqual(gamescope.get_visualization(env, run=run), mode)
            state["effect"] = gamescope.ANALYSIS_EFFECT
            del calls[:]
            gamescope.set_visualization("off", env, run=run)
            self.assertIn(["-remove", gamescope.EFFECT_ATOM], calls)
            state["effect"] = "someone_elses.fx"
            del calls[:]
            gamescope.set_visualization("off", env, run=run)
            self.assertNotIn(["-remove", gamescope.EFFECT_ATOM], calls)


if __name__ == "__main__":
    unittest.main()
