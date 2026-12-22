"""Opt in with RB_DOCKER_TESTS=1 after building both images."""

import os
import subprocess
import unittest
from threading import Timer

from benchmark.isolation import Budget, Fault, Sandbox
from benchmark.runner import Tools
from runner.fixture import MockResearch

from .test_runner import POLICY, valid_video

CUBE = b"""
import bpy
bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,.5))
bpy.context.object.data.materials.append(bpy.data.materials.new(name='finish'))
"""


@unittest.skipUnless(os.getenv("RB_DOCKER_TESTS") == "1", "requires local images")
class Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = Sandbox("blender")
        cls.film = Sandbox("threejs")

    def test_workspace_isolation_and_crash(self):
        first = self.model.run(
            "model",
            {"model.py": CUBE + b"open('/work/marker','w').write('test')"},
            Budget(30),
        )
        self.assertEqual(set(first), {"rickshaw.blend", "operations.json"})
        self.model.run(
            "model",
            {
                "model.py": CUBE
                + b"""
import os
assert not os.path.exists('/work/marker')
assert not os.path.exists('/var/run/docker.sock')
assert 'RB_DOCKER_TESTS' not in os.environ
"""
            },
            Budget(30),
        )
        for code in (b"import os;os._exit(5)", b"pass"):
            with self.assertRaisesRegex(Fault, "invalid_scene"):
                self.model.run("model", {"model.py": code}, Budget(30))
        with self.assertRaisesRegex(Fault, "forbidden_tool"):
            self.film.run("model", {"model.py": CUBE}, Budget(30))

    def test_missing_texture(self):
        script = (
            CUBE
            + b"""
image=bpy.data.images.new("missing",width=4,height=4)
image.source='FILE'
image.filepath='/work/absent.png'
image.use_fake_user=True
"""
        )
        with self.assertRaisesRegex(Fault, "invalid_scene"):
            Tools(self.model, MockResearch(), Budget(30)).model(script)

    def test_timeout_cancel_cleanup(self):
        for reason in ("timeout", "cancelled"):
            b = Budget(1.5 if reason == "timeout" else 30)
            if reason == "cancelled":
                Timer(1.5, b.cancel.set).start()
            with self.assertRaisesRegex(Fault, reason):
                self.model.run("model", {"model.py": b"import time;time.sleep(60)"}, b)

    def test_short_long(self):
        for n in (899, 901):
            video = subprocess.check_output(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--network=none",
                    "--entrypoint",
                    "ffmpeg",
                    self.film.image,
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=s=1920x1080:r=30",
                    "-frames:v",
                    str(n),
                    "-c:v",
                    "libx264",
                    "-threads",
                    "2",
                    "-preset",
                    "ultrafast",
                    "-movflags",
                    "frag_keyframe+empty_moov",
                    "-f",
                    "mp4",
                    "pipe:1",
                ],
                timeout=90,
            )
            t = Tools(self.film, MockResearch(), Budget(60))
            t.files["mp4"] = video
            probe = t.inspect()
            self.assertEqual(len(probe["frames"]), n)
            self.assertFalse(valid_video(probe, POLICY))
            self.assertEqual(t.files["mp4"], video)
