import logging
import os
import tempfile
import unittest
from types import SimpleNamespace

from streamhdr.freeze import Freezer


class FreezerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.flag = os.path.join(folder.name, "render_pause")
        self.freezer = Freezer(SimpleNamespace(render_pause=self.flag), logging.getLogger("test"))

    def test_freeze_writes_our_pid_and_release_removes_it(self):
        self.freezer.freeze()
        with open(self.flag, encoding="ascii") as handle:
            self.assertEqual(int(handle.read()), os.getpid())
        self.freezer.release()
        self.assertFalse(os.path.exists(self.flag))

    def test_release_without_a_freeze_leaves_the_file_alone(self):
        open(self.flag, "w").close()
        self.freezer.release()
        self.assertTrue(os.path.exists(self.flag))

    def test_clean_up_removes_a_left_over_file(self):
        open(self.flag, "w").close()
        self.freezer.clean_up()
        self.assertFalse(os.path.exists(self.flag))
