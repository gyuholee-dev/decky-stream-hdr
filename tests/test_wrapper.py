import dataclasses
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from streamhdr import lsfg, wrapper
from streamhdr.paths import Paths

from . import lsfg_env

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ELF_V1 = b"\x7fELF-original-v1"
ELF_V2 = b"\x7fELF-steam-update-v2"


class WrapperTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        home = os.path.join(self.tmp, "home")
        plugin_dir = os.path.join(self.tmp, "plugin")
        os.makedirs(os.path.join(plugin_dir, "bin"))
        os.makedirs(os.path.join(plugin_dir, "py_modules", "streamhdr"))
        shutil.copy(
            os.path.join(REPO, "py_modules", "streamhdr", "streaming_client.sh.tmpl"),
            os.path.join(plugin_dir, "py_modules", "streamhdr"),
        )
        with open(os.path.join(plugin_dir, "bin", "sdl_hdr_shim.so"), "wb") as handle:
            handle.write(b"\x7fELF-shim")
        self.paths = Paths.for_user(home, plugin_dir)
        os.makedirs(os.path.dirname(self.paths.client))
        self.write_client(ELF_V1)

    def write_client(self, data):
        with open(self.paths.client, "wb") as handle:
            handle.write(data)
        os.chmod(self.paths.client, 0o755)

    def read(self, path):
        with open(path, "rb") as handle:
            return handle.read()


CONFIG = lsfg_env.V2_CONFIG


class FrameGenerationTests(WrapperTestCase):
    """The switch that hands the stream to LSFG-VK."""

    def run_client(self, kind=None, before=None, args=()):
        """Starts a stand-in for the original client; `kind` is the version of LSFG-VK the flag was written for.
        `before` runs after the flag was written and before the client starts."""
        wrapper.install(self.paths)
        if kind:
            lsfg_env.build(self.paths, kind)
            result = lsfg.check(self.paths)
            wrapper.set_lsfg(self.paths, True, result.kind, result.stamp)
        if before:
            before()
        with open(self.paths.real, "w") as handle:
            handle.write(
                '#!/bin/sh\necho "OFF=$DISABLE_LSFGVK V1=$LSFG_PROCESS ON=$STREAMHDR_LSFG PROFILE=$LSFGVK_PROFILE NOHDR=$STREAMHDR_NO_HDR PRELOAD=$LD_PRELOAD"\n'
            )
        os.chmod(self.paths.real, 0o755)
        env = dict(os.environ)
        for name in ("LD_PRELOAD", "LSFGVK_PROFILE", "LSFG_PROCESS", "STREAMHDR_NO_HDR", "STREAMHDR_LSFG", "DISABLE_LSFGVK"):
            env.pop(name, None)
        env["HOME"] = os.path.dirname(os.path.dirname(os.path.dirname(self.paths.lsfg_config)))
        env["GAMESCOPE_WAYLAND_DISPLAY"] = "gamescope-0" if self.game_mode else ""
        result = subprocess.run([self.paths.client, *args], capture_output=True, text=True, env=env)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return result.stdout.strip()

    game_mode = True

    def test_desktop_mode_runs_the_original_untouched(self):
        self.game_mode = False
        wrapper.set_enabled(self.paths, True)
        self.assertEqual(self.run_client("v2"), "OFF= V1= ON= PROFILE= NOHDR= PRELOAD=")
        self.assertFalse(os.path.exists(self.paths.stream_event))

    def preload(self, hdr=True):
        return "NOHDR=%s PRELOAD=%s" % ("" if hdr else "1", self.paths.shim)

    def off(self):
        return "OFF=1 V1= ON= PROFILE= " + self.preload()

    def test_off_switches_the_layer_off(self):
        wrapper.set_enabled(self.paths, True)
        self.assertEqual(self.run_client(), self.off())

    def test_version_2_hands_over_the_profile_of_the_plugin(self):
        wrapper.set_enabled(self.paths, True)
        before = lambda: lsfg.ensure_profile(self.paths)
        for args in ((), ("--gameid", "1234", "--appid", "1234", "--server", "x")):
            self.assertEqual(self.run_client("v2", before=before, args=args), "OFF= V1= ON=1 PROFILE=StreamHDR " + self.preload())

    def test_version_2_without_the_profile_stays_off(self):
        wrapper.set_enabled(self.paths, True)
        self.assertEqual(self.run_client("v2"), self.off())

    def read_config(self):
        return self.read(self.paths.lsfg_config).decode()

    def test_the_plugin_profile_is_only_added_and_settings_are_kept(self):
        lsfg_env.build(self.paths, "v2")
        lsfg.ensure_profile(self.paths)
        self.assertTrue(self.read_config().startswith(CONFIG))
        self.assertIn('name = "StreamHDR"\nactive_in = ["%s"]' % lsfg.LIST_ID, self.read_config())
        changed = self.read_config().replace("multiplier = 2", "multiplier = 3")
        lsfg_env.build(self.paths, "v2", config=changed)
        lsfg.ensure_profile(self.paths)
        self.assertEqual(self.read_config(), changed)

    def test_the_profile_is_only_made_for_version_2(self):
        self.assertFalse(lsfg.available(self.paths))
        lsfg_env.build(self.paths, "v1")
        self.assertFalse(lsfg.available(self.paths))
        lsfg.ensure_profile(self.paths)
        self.assertNotIn("StreamHDR", self.read_config())
        lsfg_env.build(self.paths, "v2")
        self.assertTrue(lsfg.available(self.paths))

    def test_version_1_names_the_selected_profile(self):
        wrapper.install(self.paths)
        wrapper.set_enabled(self.paths, True)
        self.assertEqual(self.run_client("v1"), "OFF= V1=decky-lsfg-vk ON=1 PROFILE= " + self.preload())

    def test_version_1_without_a_selected_profile_stays_off(self):
        wrapper.set_enabled(self.paths, True)
        before = lambda: open(self.paths.lsfg_config, "w").write("version = 1\n[global]\n")
        self.assertEqual(self.run_client("v1", before=before), self.off())

    def test_files_that_changed_since_the_check_keep_the_stream_without_it(self):
        def update_lossless_scaling():
            with open(os.path.join(self.paths.ls_dir, "lsfg-vk.dll"), "w") as handle:
                handle.write("the dll after an update")

        wrapper.set_enabled(self.paths, True)
        self.assertEqual(self.run_client("v2", before=update_lossless_scaling), self.off())

    def test_a_layer_that_steam_does_not_offer_keeps_the_stream_without_it(self):
        folder = os.path.join(self.paths.data_dir, "layers")
        self.paths = dataclasses.replace(self.paths, steam_layer_dir=folder)
        os.makedirs(folder)
        listed = os.path.join(folder, "0.json")
        with open(listed, "w") as handle:
            handle.write('{"layer": {"name" : "VK_LAYER_VALVE_steam_overlay_64"}}')
        wrapper.install(self.paths)
        wrapper.set_enabled(self.paths, True)
        self.assertEqual(self.run_client("v2"), self.off())
        with open(listed, "w") as handle:
            handle.write('{"layer": {"name" : "VK_LAYER_LSFGVK_frame_generation"}}')
        add_profile = lambda: lsfg.ensure_profile(self.paths)
        self.assertIn("PROFILE=StreamHDR", self.run_client("v2", before=add_profile))

    def test_a_removed_file_keeps_the_stream_without_it(self):
        wrapper.set_enabled(self.paths, True)
        before = lambda: os.remove(os.path.join(self.paths.ls_dir, "Lossless.dll"))
        self.assertEqual(self.run_client("v1", before=before), self.off())

    def test_a_flag_without_a_version_does_nothing(self):
        wrapper.set_enabled(self.paths, True)
        before = lambda: wrapper.set_lsfg(self.paths, True)  # the plain flag of an older plugin
        self.assertEqual(self.run_client("v2", before=before), self.off())

    def test_the_flag_holds_what_was_checked(self):
        wrapper.set_lsfg(self.paths, True, "v1", ("/a/b c|5|7", "/d|1|2"))
        self.assertEqual(self.read(self.paths.lsfg_flag).decode(), "v1\n/a/b c|5|7\n/d|1|2\n")
        wrapper.set_lsfg(self.paths, False)
        self.assertFalse(os.path.exists(self.paths.lsfg_flag))

    def test_a_flag_that_is_already_right_is_not_written_again(self):
        wrapper.set_lsfg(self.paths, True, "v2", ("/a|1|2",))
        os.utime(self.paths.lsfg_flag, (1000, 1000))
        wrapper.set_lsfg(self.paths, True, "v2", ("/a|1|2",))
        self.assertEqual(int(os.stat(self.paths.lsfg_flag).st_mtime), 1000)
        wrapper.set_lsfg(self.paths, True, "v2", ("/a|1|3",))
        self.assertNotEqual(int(os.stat(self.paths.lsfg_flag).st_mtime), 1000)

    def test_the_check_leaves_the_configuration_alone(self):
        lsfg_env.build(self.paths, "v2")
        before = self.read(self.paths.lsfg_config)
        lsfg.check(self.paths)
        self.assertEqual(self.read(self.paths.lsfg_config), before)


class InstallTests(WrapperTestCase):
    def test_install_wraps_original_binary(self):
        self.assertEqual(wrapper.install(self.paths), "installed")
        self.assertTrue(wrapper.is_wrapper(self.paths.client))
        self.assertEqual(self.read(self.paths.real), ELF_V1)
        self.assertTrue(os.access(self.paths.client, os.X_OK))
        script = self.read(self.paths.client).decode()
        self.assertIn(self.paths.shim, script)
        self.assertIn(self.paths.flag, script)
        self.assertNotIn("__SHIM__", script)
        self.assertTrue(os.path.isfile(self.paths.shim))

    def test_original_inode_is_kept_and_client_path_is_never_empty(self):
        before = os.stat(self.paths.client).st_ino
        wrapper.install(self.paths)
        self.assertEqual(os.stat(self.paths.real).st_ino, before)
        self.assertFalse(os.path.exists(self.paths.real + ".streamhdr-tmp"))

    def test_needs_attention_tracks_missing_pieces(self):
        self.assertTrue(wrapper.needs_attention(self.paths, True))
        wrapper.install(self.paths)
        wrapper.set_enabled(self.paths, True)
        self.assertFalse(wrapper.needs_attention(self.paths, True))
        os.remove(self.paths.shim)
        self.assertTrue(wrapper.needs_attention(self.paths, True))

    def test_the_flag_must_match_what_is_wanted(self):
        wrapper.install(self.paths)
        wrapper.set_enabled(self.paths, False)
        self.assertFalse(wrapper.needs_attention(self.paths, False))
        self.assertTrue(wrapper.needs_attention(self.paths, True))
        wrapper.set_enabled(self.paths, True)
        self.assertTrue(wrapper.needs_attention(self.paths, False))

    def test_install_is_idempotent(self):
        wrapper.install(self.paths)
        self.assertEqual(wrapper.install(self.paths), "ok")
        self.assertEqual(self.read(self.paths.real), ELF_V1)

    def test_reinstall_after_steam_restores_original(self):
        wrapper.install(self.paths)
        self.write_client(ELF_V2)
        self.assertEqual(wrapper.install(self.paths), "installed")
        self.assertEqual(self.read(self.paths.real), ELF_V2)
        self.assertTrue(wrapper.is_wrapper(self.paths.client))

    def test_outdated_wrapper_is_rewritten(self):
        wrapper.install(self.paths)
        with open(self.paths.client, "a") as handle:
            handle.write("# stale\n")
        self.assertEqual(wrapper.install(self.paths), "updated")
        self.assertNotIn("# stale", self.read(self.paths.client).decode())

    def test_missing_client_raises(self):
        os.remove(self.paths.client)
        with self.assertRaises(wrapper.WrapperError) as raised:
            wrapper.install(self.paths)
        self.assertEqual(raised.exception.code, "client_not_found")

    def test_wrapper_without_saved_original_raises(self):
        wrapper.install(self.paths)
        os.remove(self.paths.real)
        with self.assertRaises(wrapper.WrapperError) as raised:
            wrapper.install(self.paths)
        self.assertEqual(raised.exception.code, "original_missing")

    def test_unknown_format_is_left_untouched(self):
        self.write_client(b"not an elf file")
        with self.assertRaises(wrapper.WrapperError) as raised:
            wrapper.install(self.paths)
        self.assertEqual(raised.exception.code, "unknown_format")
        self.assertEqual(self.read(self.paths.client), b"not an elf file")

    def test_missing_bundled_shim_raises(self):
        os.remove(self.paths.shim_src)
        with self.assertRaises(wrapper.WrapperError) as raised:
            wrapper.install(self.paths)
        self.assertEqual(raised.exception.code, "shim_missing")
        self.assertEqual(self.read(self.paths.client), ELF_V1)

    def test_changed_bundled_shim_is_copied_again(self):
        wrapper.install(self.paths)
        with open(self.paths.shim_src, "wb") as handle:
            handle.write(b"\x7fELF-shim-new")
        wrapper.install(self.paths)
        self.assertEqual(self.read(self.paths.shim), b"\x7fELF-shim-new")


class RestoreTests(WrapperTestCase):
    def test_restore_puts_original_back(self):
        wrapper.install(self.paths)
        self.assertTrue(wrapper.restore(self.paths))
        self.assertEqual(self.read(self.paths.client), ELF_V1)
        self.assertFalse(os.path.exists(self.paths.real))

    def test_restore_when_not_installed_does_nothing(self):
        self.assertFalse(wrapper.restore(self.paths))
        self.assertEqual(self.read(self.paths.client), ELF_V1)

    def test_restore_drops_stale_copy_after_steam_restored_original(self):
        wrapper.install(self.paths)
        self.write_client(ELF_V2)
        self.assertTrue(wrapper.restore(self.paths))
        self.assertEqual(self.read(self.paths.client), ELF_V2)
        self.assertFalse(os.path.exists(self.paths.real))

    def test_uninstall_removes_plugin_files(self):
        wrapper.install(self.paths)
        wrapper.set_enabled(self.paths, True)
        wrapper.uninstall(self.paths)
        self.assertEqual(self.read(self.paths.client), ELF_V1)
        self.assertFalse(os.path.exists(self.paths.shim))
        self.assertFalse(os.path.exists(self.paths.flag))


class FlagTests(WrapperTestCase):
    def test_enable_and_disable(self):
        self.assertFalse(wrapper.is_enabled(self.paths))
        wrapper.set_enabled(self.paths, True)
        self.assertTrue(wrapper.is_enabled(self.paths))
        wrapper.set_enabled(self.paths, False)
        self.assertFalse(wrapper.is_enabled(self.paths))

    def test_disable_without_flag_is_fine(self):
        wrapper.set_enabled(self.paths, False)

    def test_status_reports_state(self):
        wrapper.install(self.paths)
        wrapper.set_enabled(self.paths, True)
        self.assertEqual(
            wrapper.status(self.paths),
            {
                "client_found": True,
                "wrapped": True,
                "original_saved": True,
                "shim_installed": True,
                "enabled": True,
            },
        )


class WrapperScriptTests(WrapperTestCase):
    """Runs the generated script with a stand-in for the real client."""

    def setUp(self):
        super().setUp()
        game_mode = mock.patch.dict(os.environ, {"GAMESCOPE_WAYLAND_DISPLAY": "gamescope-0"})
        game_mode.start()
        self.addCleanup(game_mode.stop)

    def run_wrapper(self, preload=None):
        wrapper.install(self.paths)
        with open(self.paths.real, "w") as handle:
            handle.write('#!/bin/sh\necho "PRELOAD=$LD_PRELOAD ARGS=$*"\n')
        os.chmod(self.paths.real, 0o755)
        env = dict(os.environ)
        env.pop("LD_PRELOAD", None)
        if preload:
            env["LD_PRELOAD"] = preload
        result = subprocess.run([self.paths.client, "--a", "b"], capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_the_library_is_loaded_even_with_hdr_off(self):
        self.assertEqual(self.run_wrapper(), "PRELOAD=%s ARGS=--a b" % self.paths.shim)

    def test_the_previous_streams_gamut_is_removed(self):
        os.makedirs(self.paths.data_dir, exist_ok=True)
        with open(self.paths.host_gamut, "w") as handle:
            handle.write("BT.2020 HDR\n")
        self.run_wrapper()
        self.assertFalse(os.path.exists(self.paths.host_gamut))

    def test_flag_present_sets_preload(self):
        wrapper.set_enabled(self.paths, True)
        self.assertEqual(self.run_wrapper(), "PRELOAD=%s ARGS=--a b" % self.paths.shim)

    def run_display(self, upscale=True, gamescope=True, second_screen=True):
        sockets = os.path.join(self.tmp, "unix")
        with open(sockets, "w") as handle:
            handle.write("0: 2 0 10000 0001 01 1 @/tmp/.X11-unix/X0\n")
            if second_screen:
                handle.write("0: 2 0 10000 0001 01 2 @/tmp/.X11-unix/X1\n")
        self.paths = dataclasses.replace(self.paths, unix_sockets=sockets)
        wrapper.install(self.paths)
        wrapper.set_upscale(self.paths, upscale)
        with open(self.paths.real, "w") as handle:
            handle.write('#!/bin/sh\necho "$DISPLAY"\n')
        os.chmod(self.paths.real, 0o755)
        env = dict(os.environ, DISPLAY=":0", GAMESCOPE_WAYLAND_DISPLAY="gamescope-0")
        if not gamescope:
            del env["GAMESCOPE_WAYLAND_DISPLAY"]
        result = subprocess.run([self.paths.client], capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip(), os.path.isfile(self.paths.stream_screen)

    def test_a_stream_to_scale_up_starts_on_the_second_screen(self):
        self.assertEqual(self.run_display(), (":1", True))

    def test_it_stays_on_the_first_screen_without_upscaling(self):
        self.assertEqual(self.run_display(upscale=False), (":0", False))

    def test_it_stays_on_the_first_screen_outside_game_mode(self):
        self.assertEqual(self.run_display(gamescope=False), (":0", False))

    def test_it_stays_on_the_first_screen_when_there_is_only_one(self):
        self.assertEqual(self.run_display(second_screen=False), (":0", False))

    def test_existing_preload_is_kept(self):
        wrapper.set_enabled(self.paths, True)
        self.assertEqual(self.run_wrapper("/other.so"), "PRELOAD=%s:/other.so ARGS=--a b" % self.paths.shim)

    def test_the_start_event_carries_the_pid_of_the_client(self):
        wrapper.install(self.paths)
        with open(self.paths.real, "w") as handle:
            handle.write('#!/bin/sh\necho "PID=$$"\n')
        os.chmod(self.paths.real, 0o755)
        result = subprocess.run([self.paths.client], capture_output=True, text=True)
        client_pid = result.stdout.strip().split("=")[1]
        with open(self.paths.stream_event) as handle:
            self.assertEqual(handle.read(), "start %s\n" % client_pid)

    def test_a_failing_event_write_does_not_stop_the_client(self):
        wrapper.install(self.paths)
        os.remove(self.paths.stream_event) if os.path.exists(self.paths.stream_event) else None
        shutil.rmtree(self.paths.data_dir)  # the event file can no longer be written
        with open(self.paths.real, "w") as handle:
            handle.write('#!/bin/sh\necho started\n')
        os.chmod(self.paths.real, 0o755)
        result = subprocess.run([self.paths.client], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "started")
        self.assertEqual(result.stderr, "")

    def test_an_older_wrapper_is_still_recognised_and_updated(self):
        wrapper.install(self.paths)
        old = self.read(self.paths.client).decode().replace("streamhdr-wrapper v14", "streamhdr-wrapper v1")
        with open(self.paths.client, "w") as handle:
            handle.write(old)
        self.assertTrue(wrapper.is_wrapper(self.paths.client))
        self.assertEqual(wrapper.install(self.paths), "updated")

    def test_missing_shim_file_skips_preload(self):
        wrapper.set_enabled(self.paths, True)
        out = self.run_wrapper()
        os.remove(self.paths.shim)
        result = subprocess.run([self.paths.client], capture_output=True, text=True)
        self.assertIn("PRELOAD= ", result.stdout)
        self.assertIn("PRELOAD=", out)


if __name__ == "__main__":
    unittest.main()
