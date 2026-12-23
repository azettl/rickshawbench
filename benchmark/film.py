"""Independent, read-only inspection of the original encoded stream."""

from fractions import Fraction


def valid_video(probe, policy):
    try:
        (stream,) = probe["streams"]
        frames = probe["frames"]
        fps = policy["fps"]
        if (
            probe.get("decode_errors")
            or "mp4" not in probe["format"]["format_name"].split(",")
            or stream["codec_type"] != "video"
            or stream["codec_name"] != policy["codec"]
            or any(stream[k] != policy[k] for k in ("width", "height"))
            or len(frames) != policy["frames"]
            or any(
                Fraction(stream[key]) != fps
                for key in ("avg_frame_rate", "r_frame_rate")
            )
        ):
            return False
        start = Fraction(frames[0]["pts_time"])
        last = start - 1
        for index, frame in enumerate(frames):
            pts = Fraction(frame["pts_time"])
            if (
                pts <= last
                or abs((pts - start) * fps - index)
                > policy["max_timestamp_error_frames"]
            ):
                return False
            last = pts
        end = last + Fraction(frames[-1]["duration_time"])
        return (
            abs((end - start) * fps - len(frames))
            <= policy["max_timestamp_error_frames"]
        )
    except (ValueError, TypeError, KeyError, IndexError, ZeroDivisionError):
        return False


def valid_orbit(report):
    """Match the orbit-1 camera to the inspected bounds at each frame."""
    import math
    try:
        if report["preset"] != "orbit-1" or report["fps"] != 24 or len(report["camera"]) != 288:
            return False
        x, y, z, u, v, w = report["inspection"]["bounds"]
        if not (x < u and y < v and z < w):
            return False
        pitch = 0.16
        radius = math.hypot(u-x, w-z) / 2
        distance = radius + ((v-y)/2 + radius*math.sin(pitch))*1.07/math.tan(31*math.pi/360)
        cp, sp = math.cos(pitch), math.sin(pitch)
        for i, pose in enumerate(report["camera"]):
            angle = 2*math.pi*i/288 + math.pi/5
            s, c = math.sin(angle), math.cos(angle)
            expected = [-c, 0, -s, 0, -s*sp, cp, c*sp, 0, s*cp, sp, -c*cp, 0,
                        (x+u)/2+s*cp*distance, (y+v)/2+sp*distance,
                        (z+w)/2-c*cp*distance, 1, 31, 1]
            if not all(math.isfinite(a) and math.isclose(a, b, abs_tol=1e-6)
                       for a, b in zip(pose, expected, strict=True)):
                return False
        return True
    except (ValueError, KeyError, TypeError, OverflowError):
        return False
