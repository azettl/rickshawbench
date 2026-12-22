"""Disposable, offline tool invocations. Generated files never execute on the host."""

import io
import json
import re
import subprocess
import tempfile
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from threading import Event

from .revisions import TRACKS, digest

LIMIT = 128 * 1024 * 1024
RUNTIME = {
    "index.html",
    "capture.js",
    "vendor/three.module.js",
    "vendor/three.core.js",
    "vendor/LICENSE",
    "vendor/package.json",
    "vendor/loaders/GLTFLoader.js",
    "vendor/utils/SkeletonUtils.js",
    "vendor/utils/BufferGeometryUtils.js",
}
OUTPUTS = {
    "probe": {"versions.json", *RUNTIME},
    "model": {"rickshaw.blend", "operations.json"},
    "export": {"rickshaw.glb", "model.json"},
    "capture": {"film.json", "rickshaw.mp4"},
    "inspect": {"probe.json"},
}


class Fault(Exception):
    """Only protocol reason codes may cross the public boundary."""


@dataclass
class Budget:
    seconds: float = 3600
    cancel: Event = field(default_factory=Event)
    started: float = field(default_factory=time.monotonic)
    wall_started: float = field(default_factory=time.time)

    def check(self):
        if self.cancel.is_set():
            raise Fault("cancelled")
        # On macOS monotonic time can pause during laptop sleep. Expire on
        # either clock, so sleep and backward clock changes cannot add time.
        if (
            time.monotonic() - self.started >= self.seconds
            or time.time() - self.wall_started >= self.seconds
        ):
            raise Fault("timeout")


def pack(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name), data)
    return out.getvalue()


def unpack(blob, expected):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        entries = archive.infolist()
        if (
            len(entries) != len(expected)
            or set(archive.namelist()) != expected
            or any(f.compress_type != zipfile.ZIP_STORED for f in entries)
            or sum(f.file_size for f in entries) > LIMIT
        ):
            raise Fault("runner_fault")
        return {name: archive.read(name) for name in expected}


class Sandbox:
    def __init__(self, track):
        if track not in TRACKS:
            raise ValueError("Unknown track")
        self.track = track
        self.log = []
        self.image = subprocess.check_output(
            [
                "docker",
                "image",
                "inspect",
                "--format",
                "{{.Id}}",
                f"rickshawbench-{track}:1",
            ],
            timeout=15,
            text=True,
        ).strip()
        if not re.fullmatch("sha256:[0-9a-f]{64}", self.image):
            raise Fault("runner_fault")
        self.runtime = self.run("probe", {}, Budget(45))
        versions = json.loads(self.runtime.pop("versions.json"))
        if (
            versions["threejs"] != "0.188.0"
            or versions["browser"] != "156.0.8078.159"
            or versions["encoder"] != "7.1.6"
            or versions["blender"] != ("4.3.2" if track == "blender" else None)
        ):
            raise Fault("runner_fault")
        self.environment = {
            **versions,
            "image_sha256": self.image[7:],
            "tools": ["web", "editor", "browser", "ffmpeg"]
            + (["blender"] if track == "blender" else []),
        }

    def run(self, action, files, budget):
        budget.check()
        if action not in OUTPUTS or (
            action in ("model", "export") and self.track != "blender"
        ):
            self.log.append({"tool": "denied"})
            raise Fault("forbidden_tool")
        if sum(map(len, files.values())) > LIMIT:
            raise Fault("invalid_scene")
        name = "rb-" + uuid.uuid4().hex
        args = [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "-i",
            "--name",
            name,
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--pids-limit=192",
            "--cpus=4",
            "--memory=3g",
            "--memory-swap=3g",
            "--ulimit",
            "nofile=1024:1024",
            "--log-driver=none",
            "--tmpfs=/work:rw,noexec,nosuid,nodev,size=512m,uid=65534,gid=65534",
            "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=768m,mode=1777",
            self.image,
            action,
        ]
        event = {
            "tool": action,
            "inputs": {p: digest(data) for p, data in files.items()},
        }
        self.log.append(event)
        with tempfile.TemporaryFile() as inp, tempfile.TemporaryFile() as out:
            inp.write(pack(files))
            inp.seek(0)
            proc = subprocess.Popen(
                args, stdin=inp, stdout=out, stderr=subprocess.DEVNULL
            )
            try:
                while proc.poll() is None:
                    budget.check()
                    if out.tell() > LIMIT:
                        raise Fault("runner_fault")
                    time.sleep(0.1)
                budget.check()
                if proc.returncode:
                    if proc.returncode == 70 and action == "capture":
                        raise Fault("capture_fault")
                    if proc.returncode in (125, 126, 127) or action == "probe":
                        raise Fault("runner_fault")
                    raise Fault(
                        "invalid_video" if action == "inspect" else "invalid_scene"
                    )
                if out.tell() > LIMIT:
                    raise Fault("runner_fault")
                out.seek(0)
                data = unpack(out.read(), OUTPUTS[action])
                event["outputs"] = {p: digest(blob) for p, blob in data.items()}
                return data
            finally:
                if proc.poll() is None:
                    try:
                        subprocess.run(
                            ["docker", "rm", "-f", name],
                            timeout=15,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            check=False,
                        )
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                        proc.wait()
