"""What the panel shows for every combination of the two states (src/view.ts), run with node."""
import json
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = ("starting", "ready", "error", "safe")
STREAM = ("none", "applied", "missed")

# (plugin, stream): (blue notice, everything locked, only the options frozen during a stream locked)
STREAMING = ("streaming", False, True)
EXPECTED = {
    ("starting", "none"): ("starting", True, False),
    ("starting", "applied"): STREAMING,
    ("starting", "missed"): ("missedStarting", True, False),
    ("ready", "none"): (None, False, False),
    ("ready", "applied"): STREAMING,
    ("ready", "missed"): ("missedReady", True, False),
    ("error", "none"): (None, False, False),
    ("error", "applied"): STREAMING,
    ("error", "missed"): (None, False, False),
    # safe mode looks the same whatever the stream does
    ("safe", "none"): ("safe", False, False),
    ("safe", "applied"): ("safe", False, False),
    ("safe", "missed"): ("safe", False, False),
}


class ViewTest(unittest.TestCase):
    def test_every_combination(self):
        for (key, view) in self.views(False).items():
            self.assertEqual((view["notice"], view["lockAll"], view["lockStreamFrozen"], view["demo"]), EXPECTED[key] + (False,), key)
            self.assertEqual(view["safe"], key[0] == "safe", key)

    def test_demo_hides_every_state(self):
        for (key, view) in self.views(True).items():
            self.assertEqual(view, {"notice": None, "lockAll": False, "lockStreamFrozen": False, "demo": True, "safe": False}, key)

    def views(self, demo):
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        script = (
            "import { panelView } from %s;"
            "const all = [];"
            "for (const p of %s) for (const s of %s) all.push([p, s, panelView(p, s, %s)]);"
            "console.log(JSON.stringify(all));"
        ) % (json.dumps("file://" + os.path.join(ROOT, "src", "view.ts").replace(" ", "%20")), json.dumps(PLUGIN), json.dumps(STREAM), json.dumps(demo))
        result = subprocess.run(
            [node, "--experimental-strip-types", "--input-type=module", "-e", script], capture_output=True, text=True
        )
        if "bad option" in result.stderr:
            self.skipTest("this node cannot run TypeScript")
        self.assertEqual(result.returncode, 0, result.stderr)
        views = {(p, s): v for p, s, v in json.loads(result.stdout)}
        self.assertEqual(set(views), set(EXPECTED))
        return views
