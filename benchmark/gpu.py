"""Offline Metal capture with a fresh Chromium sandbox per movie.

Only trusted harness code runs in Node. The browser receives a fixed set of
in-memory resources. No WebGL fallback is permitted. Encoding and inspection
remain in the track's pinned networkless image.
"""
import json
import os
import signal
import subprocess as sp
import tempfile
import time
from pathlib import Path

from .isolation import Sandbox, Budget, Fault, LIMIT
from .revisions import ROOT, digest, encode, verify

ENTRY = ROOT.parent / "runner/gpu.mjs"
ENCODE = ("ffmpeg -v error -f image2pipe -framerate 30 -c:v mjpeg -i pipe:0 "
          "-an -c:v libx264 -threads 3 -preset veryfast -crf 16 -pix_fmt yuv420p "
          "-movflags +faststart /tmp/film.mp4 && cat /tmp/film.mp4")


def browser_env():
    return {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}


class GPU(Sandbox):
    def __init__(self, track, release="1.1", commit=None):
        super().__init__(track)
        self.platform = json.loads(sp.check_output(
            ["node", str(ENTRY), "probe"], env=browser_env(), timeout=45))
        if "Metal" not in self.platform["gpu"] or "Apple M" not in self.platform["gpu"]:
            raise Fault("runner_fault")
        self.environment.update(browser=self.platform["browser"])
        self.environment["tools"].append("metal-" + digest(encode(self.platform))[:16])
        for path in ("index.html", "capture.js"):
            if self.runtime[path] != (ENTRY.parent / "tools" / path).read_bytes():
                raise Fault("runner_fault")

        # A city-only catalog revision keeps the existing capture policy.
        policy = verify(release)["spec"]["policy"]
        self.orbit = policy == "1.2"
        self.encoder = ENCODE
        if self.orbit:
            self.runtime["capture.js"] = sp.check_output(
                ["node", str(ENTRY.parent / "orbit.mjs")], env=browser_env(), timeout=10)
            self.encoder = ENCODE.replace("-framerate 30", "-framerate 24")
        elif policy == "1.1":
            self.runtime["capture.js"] = (ENTRY.parent / "studio.js").read_bytes()
        elif policy != "1.0":
            raise ValueError("Unregistered renderer")
        if commit:
            self.environment["harness_commit"] = commit

    def run(self, action, files, budget):
        if action != "capture":
            return super().run(action, files, budget)
        budget.check()
        expected = {"scene.js", "capture.json"}
        if self.track == "blender":
            expected.add("rickshaw.glb")
        if set(files) != expected or sum(map(len, files.values())) > LIMIT:
            raise Fault("invalid_scene")
        log = dict(tool=action, inputs={k: digest(v) for k, v in files.items()})
        self.log.append(log)
        with tempfile.TemporaryDirectory(prefix="rb-gpu-") as work:
            folder = Path(work)
            for name, body in {**self.runtime, **files, "platform.json": encode(self.platform)}.items():
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body)
            with (folder / "movie").open("wb") as target:
                self._record(folder, target, budget)
            report = json.loads((folder / "film.json").read_bytes())
            if report["platform"] != self.platform or len(report["camera"]) != (288 if self.orbit else 900):
                raise Fault("capture_fault")
            report.update(encoder=self.encoder)
            result = {"film.json": encode(report), "rickshaw.mp4": (folder / "movie").read_bytes()}
            log["outputs"] = {k: digest(v) for k, v in result.items()}
            return result

    def _record(self, folder, target, budget):
        args = ["docker", "run", "--rm", "--pull=never", "-i", "--network=none",
                "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                "--user=65534:65534", "--pids-limit=100", "--memory=2g",
                "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=512m,mode=1777",
                "--entrypoint", "sh", self.image, "-c", self.encoder]
        processes = []
        try:
            render = sp.Popen(["node", str(ENTRY)] + (["orbit-1"] if self.orbit else []), cwd=folder, env=browser_env(),
                              stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                              start_new_session=True)
            processes.append(render)
            encoder = sp.Popen(args, stdin=render.stdout, stdout=target,
                               stderr=sp.DEVNULL, start_new_session=True)
            processes.append(encoder)
            render.stdout.close()
            while any(p.poll() is None for p in processes):
                budget.check()
                if target.tell() > LIMIT:
                    raise Fault("capture_fault")
                time.sleep(0.1)
            budget.check()
            hints = {
                81: "Keep the loaded Blender export unchanged under Rickshaw.",
                82: "The exported object or primitive count differs from the loaded vehicle.",
                83: "The loaded materials or bounds differ from the Blender export.",
                84: "Use positive dimensions in metres and place the lowest point on Y=0.",
            }
            if render.returncode in hints or render.returncode == 65:
                fault = Fault("invalid_scene")
                fault.hint = hints.get(render.returncode)
                raise fault
            if render.returncode or encoder.returncode or not 0 < target.tell() <= LIMIT:
                raise Fault("capture_fault")
        finally:
            for proc in processes:
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                        proc.wait(timeout=5)
                    except ProcessLookupError:
                        pass
                    except sp.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait()
