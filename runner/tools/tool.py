"""One operation per disposable networkless container. Stdout carries only a stored ZIP."""

import io
import json
import math
import mimetypes
import platform
import shutil
import subprocess as sp
import sys
import threading
import re
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

BASE = Path("/opt/runner")
VENDOR = Path("/opt/three")
ENCODE = [
    "ffmpeg",
    "-v",
    "error",
    "-f",
    "image2pipe",
    "-framerate",
    "30",
    "-c:v",
    "mjpeg",
    "-i",
    "pipe:0",
    "-an",
    "-c:v",
    "libx264",
    "-threads",
    "3",
    "-preset",
    "veryfast",
    "-crf",
    "16",
    "-pix_fmt",
    "yuv420p",
    "-movflags",
    "+faststart",
    "rickshaw.mp4",
]


def write_json(name, data):
    Path(name).write_text(json.dumps(data, allow_nan=False))


def version(*args):
    text = sp.check_output(args, text=True, stderr=sp.DEVNULL).splitlines()[0]
    return re.search(r"[0-9]+(?:[.][0-9]+)+", text).group()


def probe():
    write_json(
        "versions.json",
        dict(
            os="linux",
            architecture=platform.machine(),
            threejs=json.loads((VENDOR / "package.json").read_text())["version"],
            browser=version("chromium-headless-shell", "--version"),
            encoder=version("ffmpeg", "-version").split("-")[0],
            blender=version("blender", "--version")
            if shutil.which("blender")
            else None,
        ),
    )
    # Deliver the same bytes used for rendering, even if the host checkout changes.
    paths = ["index.html", "capture.js"]
    for path in paths:
        shutil.copyfile(BASE / path, path)
    shutil.copytree(VENDOR, "vendor")
    return [
        "versions.json",
        *paths,
        *(str(p) for p in Path("vendor").rglob("*") if p.is_file()),
    ]


def render():
    files = {
        f.name: f
        for f in [
            BASE / "index.html",
            BASE / "capture.js",
            Path("scene.js"),
            Path("capture.json"),
            Path("rickshaw.glb"),
        ]
        if f.exists()
    }
    files.update(
        {
            "vendor/" + str(p.relative_to(VENDOR)): p
            for p in VENDOR.rglob("*")
            if p.is_file()
        }
    )
    poses, report = [], {}
    done = threading.Event()
    error = []
    encoder = sp.Popen(ENCODE, stdin=sp.PIPE, stdout=sp.DEVNULL)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def do_GET(self):
            path = urlsplit(self.path).path[1:]
            if path not in files:
                if path.endswith(".js"):
                    error.append("missing_module")
                    done.set()
                self.send_error(404)
                return
            data = files[path].read_bytes()
            self.send_response(200)
            self.send_header(
                "Content-Type",
                mimetypes.guess_type(path)[0] or "application/octet-stream",
            )
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            path = urlsplit(self.path)
            try:
                size = int(self.headers["Content-Length"])
                if not 0 <= size <= 10_000_000:
                    raise ValueError("Invalid frame")
                data = self.rfile.read(size)
                if path.path == "/inspect" and not report:
                    report.update(json.loads(data))
                elif (
                    path.path == f"/frame/{len(poses)}" and report and len(poses) < 900
                ):
                    pose = json.loads(parse_qs(path.query)["pose"][0])
                    if len(pose) != 18 or not all(math.isfinite(x) for x in pose):
                        raise ValueError("Invalid camera")
                    encoder.stdin.write(data)
                    poses.append(pose)
                elif path.path == "/finish" and len(poses) == 900:
                    done.set()
                else:
                    raise ValueError("Scene or capture failed")
                self.send_response(204)
                self.end_headers()
            except Exception:
                error.append("invalid_scene")
                done.set()

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = sp.Popen(
            [
                "chromium-headless-shell",
                "--no-sandbox",
                "--disable-background-networking",
                "--no-first-run",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--disable-dev-shm-usage",
                "--user-data-dir=/tmp/chrome",
                f"http://127.0.0.1:{server.server_port}/index.html?record",
            ],
            stdin=sp.DEVNULL,
            stdout=sp.DEVNULL,
        )
        try:
            while not done.wait(1):
                if browser.poll() is not None or encoder.poll() is not None:
                    raise RuntimeError("Browser stopped")
        finally:
            browser.terminate()
            encoder.stdin.close()
            result = encoder.wait(timeout=45)
            server.shutdown()
    if "missing_module" in error:
        raise SystemExit(70)
    if error or len(poses) != 900:
        raise ValueError("Invalid scene")
    if result:
        raise RuntimeError("Encoder stopped")
    write_json(
        "film.json",
        dict(
            entry="scene/index.html",
            camera=poses,
            encoder=ENCODE,
            inspection=report,
            fps=30,
        ),
    )
    return ["film.json", "rickshaw.mp4"]


def inspect_video():
    probe = sp.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-show_frames",
            "-show_entries",
            "format=format_name:stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate:frame=pts_time,duration_time",
            "-of",
            "json",
            "rickshaw.mp4",
        ],
        capture_output=True,
        check=True,
    )
    parsed = json.loads(probe.stdout)
    parsed["decode_errors"] = bool(probe.stderr)
    write_json("probe.json", parsed)
    return ["probe.json"]


def dispatch(action):
    if action == "probe":
        return probe()
    if action == "capture":
        return render()
    if action == "inspect":
        return inspect_video()
    if action in ("model", "export"):
        args = [
            "blender",
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "--threads",
            "2",
        ]
        if action == "export":
            args.append("/work/rickshaw.blend")
        sp.run(
            [
                *args,
                "--python-exit-code",
                "1",
                "--python",
                str(BASE / (action + ".py")),
            ],
            check=True,
            stdout=sys.stderr,
            stdin=sp.DEVNULL,
        )
        return (
            ["rickshaw.blend", "operations.json"]
            if action == "model"
            else ["rickshaw.glb", "model.json"]
        )
    raise ValueError("Unsupported operation")


if __name__ == "__main__":
    with zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as archive:
        for name in archive.namelist():
            if name not in (
                "model.py",
                "scene.js",
                "rickshaw.blend",
                "rickshaw.mp4",
                "rickshaw.glb",
                "capture.json",
            ):
                raise ValueError("Invalid file")
            Path(name).write_bytes(archive.read(name))
    try:
        names = dispatch(sys.argv[1])
    except (RuntimeError, BrokenPipeError, sp.TimeoutExpired) as exc:
        if sys.argv[1] == "capture":
            raise SystemExit(70) from exc
        raise
    with zipfile.ZipFile(
        sys.stdout.buffer, "w", compression=zipfile.ZIP_STORED
    ) as output:
        for name in names:
            if Path(name).is_symlink() or not Path(name).is_file():
                raise ValueError("Invalid output")
            output.write(name)
