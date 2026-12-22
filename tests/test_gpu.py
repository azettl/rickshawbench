"""Check both rendering paths without a live client or reference network."""
import os
import unittest
from threading import Event
from benchmark.gpu import GPU
from benchmark.runner import execute
from benchmark.revisions import ROOT, digest
from runner.fixture import MockResearch, Fixture
from tests.test_runner import job


@unittest.skipUnless(os.environ.get("RB_GPU_TESTS") == "1", "Needs Apple Metal, Chrome and Docker")
class MetalCapture(unittest.TestCase):
    def test_both_tracks(self):
        platform = None
        for track in ("threejs", "blender"):
            with self.subTest(track=track):
                sandbox = GPU(track)
                if platform:
                    self.assertEqual(platform, sandbox.platform)
                platform = sandbox.platform
                task = (ROOT / f"releases/1.1/pune/{track}.txt").read_bytes()
                slot = dict(job(sandbox), release="1.1", sha256=digest(task), content=task.decode())
                result, files = execute(slot, Fixture(), sandbox, MockResearch(), Event())
                self.assertEqual(result["events"][-1]["state"], "qualified", result["validation"])
                self.assertEqual("glb" in files, track == "blender")
                print(track, sandbox.platform, len(files["mp4"]), flush=True)
