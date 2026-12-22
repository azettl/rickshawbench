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
