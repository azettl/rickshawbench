import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from benchmark.gpu import GPU
from benchmark.review import measure


import unittest
from io import BytesIO
from zipfile import ZipFile
from benchmark.review import film_report, inspect_archive, portable_check
from tests.test_runner import probe, POLICY


class Review(unittest.TestCase):
    def test_video(self):
        self.assertAlmostEqual(film_report(probe(), POLICY)["seconds"], 30, places=6)
        for n in (899, 901):
            self.assertEqual(film_report(probe(n), POLICY)["reason"], "frame_count")
        audio = {"codec_type": "audio", "duration": 30}
        for data, reason in [
            (dict(probe(897), streams=probe()["streams"] + [audio]), "streams"),
            (dict(probe(), streams=[audio]), "streams"),
            (dict(probe(), streams=[]), "streams"),
            (dict(probe(), format={"format_name": "avi"}), "container"),
            (dict(probe(), decode_errors=True), "decode"),
            (dict(probe(), frames=probe()["frames"][:-12]), "frame_count"),
        ]:
            self.assertEqual(film_report(data, POLICY)["reason"], reason)
        broken = probe()
        broken["frames"][31]["pts_time"] = "0"
        self.assertEqual(film_report(broken, POLICY)["reason"], "timing")

    def test_archive(self):
        for name, value in [
            ("../a", ""),
            ("/a", ""),
            ("a", "api_key='example_value'"),
            ("scene/scene.js", "import './forbidden.js'"),
        ]:
            with ZipFile(BytesIO(), "w") as archive:
                archive.writestr(name, value)
                with self.assertRaises(ValueError):
                    inspect_archive(archive)
        with self.assertRaises(ValueError):
            portable_check(b"bad")


@unittest.skipUnless(os.getenv("RB_GPU_TESTS") == "1", "Needs offline GPU fixture")
class RejectSubstitutes(unittest.TestCase):
    def test_bad_geometry(self):
        gpu = GPU("threejs")
        for code in [
            "",
            "const m=new THREE.Mesh(new THREE.PlaneGeometry(),new THREE.MeshBasicMaterial());m.position.y=.5;root.add(m);",
            "throw Error('missing asset');",
        ]:
            with self.subTest(code=code), TemporaryDirectory() as work:
                source = Path(work) / "source.zip"
                with ZipFile(source, "w") as archive:
                    for name, body in gpu.runtime.items():
                        archive.writestr("scene/" + name, body)
                    archive.writestr(
                        "scene/scene.js",
                        "export function build({root,THREE}){" + code + "}",
                    )
                    archive.writestr("scene/capture.json", '{"blender":false}')
                with self.assertRaises(subprocess.CalledProcessError) as err:
                    measure(source, gpu.platform, {})
                self.assertEqual(err.exception.returncode, 65)
