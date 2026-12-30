import dataclasses
import os
import subprocess
import unittest

from streamhdr import lsfg

from . import lsfg_env
from .test_wrapper import WrapperTestCase


class CheckTests(WrapperTestCase):
    """Frame generation is only allowed when everything is known to hold; every way it can fail has a reason."""

    def reason(self, **build):
        lsfg_env.build(self.paths, **build)
        return lsfg.check(self.paths).reason

    def test_version_2_with_everything_in_place(self):
        lsfg_env.build(self.paths, "v2")
        result = lsfg.check(self.paths)
        self.assertEqual((result.reason, result.kind), ("ready", "v2"))
        self.assertEqual(len(result.stamp), 2)  # the engine library and the DLL
        self.assertTrue(result.stamp[1].startswith(os.path.join(self.paths.ls_dir, "lsfg-vk.dll") + "|"))

    def test_version_1_with_everything_in_place(self):
        lsfg_env.build(self.paths, "v1")
        result = lsfg.check(self.paths)
        self.assertEqual((result.reason, result.kind), ("ready", "v1"))
        self.assertTrue(result.stamp[1].startswith(os.path.join(self.paths.ls_dir, "Lossless.dll") + "|"))

    def test_nothing_installed(self):
        self.assertEqual(lsfg.check(self.paths).reason, "lsfg_missing")

    def test_the_engine_library_is_missing(self):
        layer = lsfg_env.build(self.paths, "v2")
        os.remove(os.path.normpath(os.path.join(os.path.dirname(layer), "../../../lib/liblsfg-vk-layer.so")))
        self.assertEqual(lsfg.check(self.paths).reason, "lsfg_missing")

    def test_no_configuration_or_one_of_an_unknown_version(self):
        lsfg_env.build(self.paths, "v2")
        os.remove(self.paths.lsfg_config)
        self.assertEqual(lsfg.check(self.paths).reason, "config_missing")
        lsfg_env.build(self.paths, "v2", config="version = 3\n")
        self.assertEqual(lsfg.check(self.paths).reason, "config_missing")
        lsfg_env.build(self.paths, "v2", config="[global]\n")
        self.assertEqual(lsfg.check(self.paths).reason, "config_missing")

    def test_configuration_and_engine_of_different_versions(self):
        self.assertEqual(self.reason(kind="v1", config=lsfg_env.V2_CONFIG), "engine_mismatch")

    def test_lossless_scaling_not_installed(self):
        self.assertEqual(self.reason(branch=None, dll=False), "ls_missing")

    def test_lossless_scaling_without_steams_record_cannot_be_trusted(self):
        self.assertEqual(self.reason(branch=None), "ls_branch")

    def test_lossless_scaling_is_being_updated(self):
        self.assertEqual(self.reason(flags="1026"), "ls_updating")
        self.assertEqual(self.reason(flags="34"), "ls_updating")
        self.assertEqual(self.reason(flags="36"), "ready")  # "Files Missing" after the game was started

    def test_the_wrong_branch_of_lossless_scaling(self):
        for branch in ("", "beta", "legacy_3.2", "legacy_3.1"):
            with self.subTest(branch=branch):
                self.assertEqual(self.reason(branch=branch), "ls_branch")
        self.assertEqual(self.reason(kind="v1", branch="beta"), "ls_branch")

    def test_the_dll_is_missing(self):
        self.assertEqual(self.reason(dll=False), "dll_missing")
        self.assertEqual(self.reason(kind="v1", dll=False), "dll_missing")

    def test_a_dll_of_the_other_engine_does_not_count(self):
        lsfg_env.build(self.paths, "v1")
        os.rename(os.path.join(self.paths.ls_dir, "Lossless.dll"), os.path.join(self.paths.ls_dir, "lsfg-vk.dll"))
        self.assertEqual(lsfg.check(self.paths).reason, "dll_missing")

    def test_version_1_without_a_selected_profile(self):
        self.assertEqual(self.reason(kind="v1", config="version = 1\n[global]\n"), "config_missing")

    def test_the_configured_dll_in_another_library_is_judged_by_its_own_record(self):
        other = os.path.join(self.tmp, "sd", "steamapps")
        dll = os.path.join(other, "common", "Lossless Scaling", "lsfg-vk.dll")
        os.makedirs(os.path.dirname(dll))
        open(dll, "w").write("dll")
        with open(os.path.join(other, "appmanifest_993090.acf"), "w") as handle:
            handle.write('"StateFlags" "4"\n"BetaKey" "lsfg-vk"\n')
        lsfg_env.build(self.paths, "v2", branch="beta", dll=False, dll_line='\n[global2]\ndll = "%s"\n' % dll)
        self.assertEqual(lsfg.check(self.paths).reason, "ready")

    def test_a_failed_probe_forbids_version_1(self):
        lsfg_env.build(self.paths, "v1")
        asked = []

        def probe(paths, profile, stamp):
            asked.append(profile)
            return False

        result = lsfg.check(self.paths, probe)
        self.assertEqual((result.reason, result.kind), ("probe_failed", "v1"))
        self.assertEqual(asked, ["decky-lsfg-vk"])

    def test_a_probe_that_could_not_be_run_does_not_forbid(self):
        lsfg_env.build(self.paths, "v1")
        self.assertEqual(lsfg.check(self.paths, lambda *args: None).reason, "ready")

    def test_version_2_is_not_probed(self):
        lsfg_env.build(self.paths, "v2")
        self.assertEqual(lsfg.check(self.paths, lambda *args: self.fail("probed")).reason, "ready")


class LayerListTests(WrapperTestCase):
    """A LSFG-VK installed after Steam started is not offered to the streaming client."""

    def steam(self, layer, program=b"/s/steamrt64/steam"):
        """A pretend running Steam whose container lists `layer`."""
        proc = os.path.join(self.tmp, "proc")
        process = os.path.join(proc, "42")
        folder = os.path.join(process, "root", "layers")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(process, "cmdline"), "wb") as handle:
            handle.write(program + b"\0-silent\0")
        with open(os.path.join(folder, "0.json"), "w") as handle:
            handle.write('{"layer": {"name" : "%s"}}' % layer)
        self.paths = dataclasses.replace(self.paths, proc_root=proc, steam_layer_dir="/layers")

    def test_a_layer_that_is_not_listed_asks_for_a_restart(self):
        lsfg_env.build(self.paths, "v2")
        self.steam(lsfg.LAYER_NAMES["v1"])
        self.assertEqual(lsfg.check(self.paths).reason, "steam_restart")
        self.steam(lsfg.LAYER_NAMES["v2"])
        self.assertEqual(lsfg.check(self.paths).reason, lsfg.READY)

    def test_without_a_readable_list_it_is_not_held_against(self):
        lsfg_env.build(self.paths, "v1")
        self.steam("x", program=b"/usr/bin/other")
        self.assertIsNone(lsfg.layer_listed(self.paths, lsfg.LAYER_NAMES["v1"]))
        self.assertEqual(lsfg.check(self.paths).reason, lsfg.READY)


class StampTests(WrapperTestCase):
    def test_it_changes_with_the_files(self):
        path = os.path.join(self.tmp, "dll")
        open(path, "w").write("a")
        before = lsfg.stamp_of([path])
        open(path, "w").write("longer")
        self.assertNotEqual(lsfg.stamp_of([path]), before)

    def test_a_missing_file_gives_no_stamp(self):
        self.assertEqual(lsfg.stamp_of([os.path.join(self.tmp, "nothing")]), ())


class ProbeTests(WrapperTestCase):
    def probe(self, output, error=None):
        def run(command, **kwargs):
            self.assertEqual(kwargs["env"]["LSFG_PROCESS"], "decky-lsfg-vk")
            self.assertNotIn("LD_PRELOAD", kwargs["env"])
            if error:
                raise error
            return subprocess.CompletedProcess(command, 0, stdout="", stderr=output)

        return lsfg.run_probe(self.paths, "decky-lsfg-vk", run)

    def setUp(self):
        super().setUp()
        tool = os.path.join(self.tmp, "bin")
        os.makedirs(tool)
        path = os.path.join(tool, "vulkaninfo")
        open(path, "w").write("#!/bin/sh\n")
        os.chmod(path, 0o755)
        self._path = os.environ.get("PATH", "")
        os.environ["PATH"] = tool + ":" + self._path
        self.addCleanup(os.environ.__setitem__, "PATH", self._path)

    def test_missing_shaders(self):
        self.assertFalse(self.probe("lsfg-vk: An error occurred while trying to extract the shaders, exiting:\n- Shader not found"))

    def test_extracted_shaders(self):
        self.assertTrue(self.probe("lsfg-vk: Shaders extracted successfully.\nlsfg-vk: Vulkan instance layer initialized"))

    def test_an_answer_that_says_neither_proves_nothing(self):
        self.assertIsNone(self.probe("some other output"))

    def test_a_probe_that_hangs_counts_against(self):
        self.assertFalse(self.probe("", subprocess.TimeoutExpired("vulkaninfo", 15)))

    def test_a_probe_that_cannot_start(self):
        self.assertIsNone(self.probe("", OSError("no")))

    def test_no_vulkaninfo(self):
        os.environ["PATH"] = "/nonexistent"
        self.assertIsNone(lsfg.run_probe(self.paths, "decky-lsfg-vk", lambda *a, **k: self.fail("ran")))


class CheckerTests(WrapperTestCase):
    def test_the_answer_is_kept_while_the_files_stay_the_same(self):
        lsfg_env.build(self.paths, "v1")
        runs = []

        def run(command, **kwargs):
            runs.append(command)
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="Shaders extracted successfully.")

        checker = lsfg.Checker(run)
        saved = os.environ.get("PATH", "")
        self.addCleanup(os.environ.__setitem__, "PATH", saved)
        os.environ["PATH"] = os.path.join(self.tmp, "bin") + ":" + saved
        os.makedirs(os.path.join(self.tmp, "bin"))
        tool = os.path.join(self.tmp, "bin", "vulkaninfo")
        open(tool, "w").write("#!/bin/sh\n")
        os.chmod(tool, 0o755)
        first = checker.check(self.paths)
        self.assertEqual(checker.check(self.paths), first)
        self.assertEqual(len(runs), 1)
        with open(os.path.join(self.paths.ls_dir, "Lossless.dll"), "w") as handle:
            handle.write("a different dll")
        self.assertNotEqual(checker.check(self.paths).stamp, first.stamp)
        self.assertEqual(len(runs), 2)


if __name__ == "__main__":
    unittest.main()
