"""Rehearse the standard rotation without model credentials or live records."""
import json
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from threading import Event
from zipfile import ZipFile

from benchmark.film import valid_orbit, valid_video
from benchmark.gpu import GPU
from benchmark.isolation import Budget, Fault
from benchmark.pilot_tools import schema_for
from benchmark.review import measure
from benchmark.revisions import ROOT, TRACKS, digest, plan, read_json, resolve, verify
from benchmark.runner import Tools, execute
from runner.fixture import MockResearch, Fixture
from tests.test_runner import job, MockSandbox


class Rotation(unittest.TestCase):
    def test_prompts(self):
        old, new = verify("1.2"), verify("1.3")
        spec = new["spec"]
        policy = read_json(ROOT / "policies/1.2.json")
        self.assertEqual((spec["master"], spec["policy"], policy["repeats"]), ("1.2", "1.2", 3))
        self.assertEqual(spec["cities"], old["spec"]["cities"])
        slots = plan(old, new, dict(a=True), policy["repeats"])
        self.assertEqual(len(slots), len(spec["cities"])*6)
        for track in TRACKS:
            template = (ROOT / f"releases/1.3/{track}.txt").read_text()
            self.assertEqual(template.count("{city}"), 1)
            self.assertNotRegex(template.lower(), r"film|mp4|30.second|video")
            self.assertNotRegex(json.dumps(schema_for(track, True)), r"film|mp4|900 frames|function frame")
            self.assertIn("rickshaw.mp4", json.dumps(schema_for(track)))
            self.assertEqual("rickshaw.blend" in template, track == "blender")

    def test_reject_video_override(self):
        sandbox = MockSandbox("threejs")
        sandbox.orbit = True
        with self.assertRaisesRegex(Fault, "forbidden_tool"):
            Tools(sandbox, MockResearch(), Budget()).submit(b"fixture", b"override")

    @unittest.skipUnless(os.environ.get("RB_GPU_TESTS") == "1", "Needs Metal, Chrome and Docker")
    def test_gpu(self):
        spec = verify("1.3")["spec"]
        city = next(iter(spec["cities"]))
        for track in TRACKS:
            with self.subTest(track=track):
                sandbox = GPU(track, spec["release"])
                task = resolve(spec)[f"{city}/{track}.txt"]
                slot = dict(job(sandbox), release=spec["release"], city=city,
                            sha256=digest(task), content=task.decode())
                result, files = execute(slot, Fixture(), sandbox, MockResearch(), Event())
                self.assertEqual(result["events"][-1]["state"], "qualified", result["validation"])
                with ZipFile(BytesIO(files["evidence"])) as z:
                    report = json.loads(z.read("film.json"))
                    probe = json.loads(z.read("probe.json"))
                self.assertTrue(valid_video(probe, read_json(ROOT / "policies/1.2.json")["video"]))
                self.assertFalse(valid_video(probe, read_json(ROOT / "policies/1.1.json")["video"]))
                self.assertTrue(valid_orbit(report))
                report["camera"][10][12] += 0.1
                self.assertFalse(valid_orbit(report))
                with tempfile.TemporaryDirectory() as work:
                    source = Path(work) / "source.zip"
                    source.write_bytes(files["source"])
                    glb, metrics = measure(source, sandbox.platform, report["inspection"])
                    self.assertTrue(glb.startswith(b"glTF"))
                    self.assertEqual(metrics["flags"], [])
                print(track, sandbox.platform["gpu"], len(probe["frames"]), len(glb))
