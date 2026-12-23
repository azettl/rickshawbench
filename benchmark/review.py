"""Read-only publication checks. Do not change an original qualification."""

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import struct
import subprocess
import tempfile
import zipfile
from fractions import Fraction
from .film import valid_video
from .gpu import browser_env

RUNNER = Path(__file__).resolve().parents[1] / "runner"
SECRET = re.compile(
    rb"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-(?:proj-|ant-)?)[a-zA-Z0-9_-]{24,}|AKIA[A-Z0-9]{16}|(?i:api[_-]?key|password|access[_-]?token)\s*[:=]\s*['\"][^'\"\s]{8,}"
)


def digest(body):
    return hashlib.sha256(body).hexdigest()


def inspect_archive(archive):
    seen = set()
    if sum(e.file_size for e in archive.infolist()) > 256_000_000:
        raise ValueError("archive_size")
    for entry in archive.infolist():
        name = entry.filename
        path = PurePosixPath(name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or str(path) != name
            or "\\" in name
            or ":" in name
            or name.casefold() in seen
            or entry.external_attr >> 28 == 10
        ):
            raise ValueError("unsafe_path")
        seen.add(name.casefold())
        if not name.endswith((".glb", ".blend")) and SECRET.search(archive.read(entry)):
            raise ValueError("possible_secret")
    code = archive.read("scene/scene.js")
    if re.search(rb"""\bimport\s*(?:\(|['"]|[^;\n]*?\sfrom\s*['"])""", code):
        raise ValueError("review_import")


def film_report(probe, policy):
    frames = probe.get("frames", []) if isinstance(probe, dict) else []
    streams = probe.get("streams", []) if isinstance(probe, dict) else []
    duration = None
    try:
        duration = float(
            Fraction(frames[-1]["pts_time"])
            + Fraction(frames[-1]["duration_time"])
            - Fraction(frames[0]["pts_time"])
        )
    except (
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        ZeroDivisionError,
        OverflowError,
    ):
        pass
    if not isinstance(probe, dict) or probe.get("decode_errors"):
        reason = "decode"
    elif "mp4" not in probe.get("format", {}).get("format_name", "").split(","):
        reason = "container"
    elif len(streams) != 1 or streams[0].get("codec_type") != "video":
        reason = "streams"
    elif streams[0].get("codec_name") != policy["codec"] or any(
        streams[0].get(k) != policy[k] for k in ("width", "height")
    ):
        reason = "format"
    elif len(frames) != policy["frames"]:
        reason = "frame_count"
    elif not valid_video(probe, policy):
        reason = "timing"
    else:
        reason = None
    return dict(
        validator="film-1",
        frames=len(frames),
        seconds=duration,
        reason=reason,
        passed=reason is None,
    )


def portable_check(blob):
    if (
        len(blob) < 20
        or struct.unpack_from("<4sII", blob) != (b"glTF", 2, len(blob))
        or blob[16:20] != b"JSON"
    ):
        raise ValueError("bad_glb")
    meta = blob[20 : 20 + struct.unpack_from("<I", blob, 12)[0]]
    info = json.loads(meta)
    if (
        SECRET.search(meta)
        or not info.get("meshes")
        or any(
            "uri" in entry
            for key in ["buffers", "images"]
            for entry in info.get(key, [])
        )
    ):
        raise ValueError("unapproved_glb")


def measure(source, platform, original):
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(source) as archive:
        target = Path(tmp)
        inspect_archive(archive)
        for name in archive.namelist():
            if not name.startswith("scene/"):
                continue
            path = target / name[6:]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(name))
        if (target / "index.html").read_bytes() != (
            RUNNER / "tools/index.html"
        ).read_bytes():
            raise ValueError("unexpected_entry")
        (target / "platform.json").write_text(json.dumps(platform))
        subprocess.run(
            ["node", str(RUNNER / "gpu.mjs"), "measure"],
            cwd=tmp,
            env=browser_env(),
            timeout=100,
            check=True,
        )
        result = json.loads((target / "metrics.json").read_bytes())
        if original["meshes"] != result["original"]["meshes"] or any(
            abs(a - b) > 0.015
            for a, b in zip(
                original["bounds"], result["original"]["bounds"], strict=True
            )
        ):
            raise ValueError("source_drift")
        model = (target / "portable.glb").read_bytes()
        portable_check(model)
        return model, result


def decode_video(movie, image, policy):
    """Fully decode in the original networkless image, retaining the original bytes."""
    if not re.fullmatch("[a-f0-9]{64}", image):
        raise ValueError("unregistered image")
    args = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "-i",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--pids-limit=64",
        "--cpus=3",
        "--memory=1g",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=256m,mode=1777",
        "--entrypoint",
        "sh",
        "sha256:" + image,
        "-c",
        """set -e
          cat >/tmp/input.mp4
          ffprobe -v error -show_streams -show_frames -show_format -show_entries format=format_name:stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate:frame=pts_time,duration_time -of json /tmp/input.mp4 || exit 65
          ffmpeg -v error -xerror -threads 2 -i /tmp/input.mp4 -map 0:v:0 -f null - || exit 65""",
    ]
    with Path(movie).open("rb") as stream:
        r = subprocess.run(args, stdin=stream, capture_output=True, timeout=90)
    if r.returncode not in (0, 65):
        raise RuntimeError("decoder infrastructure failed")
    probe = json.loads(r.stdout or b"{}")
    probe["decode_errors"] = bool(r.returncode or r.stderr)
    return film_report(probe, policy)
