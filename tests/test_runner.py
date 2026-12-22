import json
import unittest
from copy import deepcopy
from io import BytesIO
from threading import Event
from unittest.mock import patch
from zipfile import ZipFile

from benchmark.film import valid_video
from benchmark.isolation import Budget, Fault, pack, unpack
from benchmark.revisions import ROOT, encode, read_json, resolve, verify

CITY = next(iter(verify("1.0")["spec"]["cities"]))
from benchmark.runner import Tools, execute, utc
from benchmark.usage import aggregate, total_tokens
from runner.fixture import EXAMPLE, Fixture, MockResearch

POLICY = read_json(ROOT / "policies/1.0.json")["video"]


def probe(n=900):
    return {
        "streams": [
            dict(
                codec_type="video",
                codec_name="h264",
                width=1920,
                height=1080,
                avg_frame_rate="30/1",
                r_frame_rate="30/1",
            )
        ],
        "format": {"format_name": "mov,mp4"},
        "frames": [
            dict(pts_time=str(i / 30), duration_time="0.033333") for i in range(n)
        ],
    }


class MockSandbox:
    def __init__(self, track):
        self.track = track
        self.environment = read_json(ROOT / f"fixtures/{track}-qualified.json")[
            "environment"
        ]
        self.log = []
        self.ops = [dict(geometry=True, transform=False)]

    def run(self, action, files, budget):
        budget.check()
        self.log.append(dict(tool=action))
        if action == "inspect":
            return {"probe.json": encode(probe(int(files["rickshaw.mp4"])))}
        if action == "capture":
            return {"film.json": encode({"inspection": {}}), "rickshaw.mp4": b"900"}
        if action == "model":
            return {
                "operations.json": encode({"updates": self.ops}),
                "rickshaw.blend": b"packed",
            }
        if action == "export":
            return {"model.json": b'{"blender":true}', "rickshaw.glb": b"mesh"}
        raise AssertionError(action)


def job(s):
    task = resolve(verify("1.0")["spec"])[f"{CITY}/{s.track}.txt"]
    from benchmark.revisions import digest

    return dict(
        model=Fixture.model,
        content=task.decode(),
        sha256=digest(task),
        queued=utc(),
        release="1.0",
        city=CITY,
        track=s.track,
        slot="test-slot",
        attempt="test-attempt",
        repeat=1,
        predecessor=None,
        retry_reason=None,
        environment=s.environment,
    )


class Runner(unittest.TestCase):
    def test_deadline_includes_sleep_and_resists_wall_clock_rollback(self):
        budget = Budget(3600, started=100, wall_started=1_000_000)
        with (
            patch("benchmark.isolation.time.monotonic", return_value=240) as mono,
            patch("benchmark.isolation.time.time", return_value=1_003_599) as wall,
        ):
            budget.check()
            wall.return_value += 1
            with self.assertRaisesRegex(Fault, "timeout"):
                budget.check()
            wall.return_value = 999_990
            mono.return_value = 3700
            with self.assertRaisesRegex(Fault, "timeout"):
                budget.check()

    def attempt(self, track, solve=None):
        s = MockSandbox(track)
        agent = Fixture()
        if solve:
            agent.solve = solve
        # The dependency archive is tested in the Docker run after npm ci.
        with patch.object(
            Tools, "archive", lambda t: t.files.update(source=b"test", rights=b"{}")
        ):
            return execute(job(s), agent, s, MockResearch(), Event())

    def test_exact_delivery_and_provenance(self):
        for track in ("threejs", "blender"):
            delivered = []

            def run(prompt, tools):
                delivered.append(prompt)
                Fixture().solve(prompt, tools)

            m, b = self.attempt(track, run)
            self.assertEqual(
                delivered, [resolve(verify("1.0")["spec"])[f"{CITY}/{track}.txt"]]
            )
            self.assertEqual(m["events"][-1]["state"], "qualified")
            self.assertEqual(total_tokens(m["usage"]), 9000)
            self.assertEqual(m["usage"]["reasoning_tokens"]["count"], 1000)
            self.assertEqual(m["evidence"]["research_sources"], 2)
            self.assertEqual(
                m["evidence"]["blender_operations"], int(track == "blender")
            )
            self.assertEqual("glb" in b, track == "blender")
            self.assertNotIn(".test", json.dumps(m))
            self.assertIn("film.json", ZipFile(BytesIO(b["evidence"])).namelist())
            s = MockSandbox(track)
            with self.assertRaises(ValueError):
                execute(
                    dict(job(s), content="different"),
                    Fixture(),
                    s,
                    MockResearch(),
                    Event(),
                )

    def test_missing_scene_and_video(self):
        for track in ("threejs", "blender"):
            for video in (None, b"900"):
                m, b = self.attempt(track, lambda p, t: t.submit(b"readme", video))
                self.assertEqual(m["validation"]["reason"], "missing_output")
                self.assertEqual(b.get("mp4"), video)

    def test_short_long_original_retained(self):
        for video in (b"899", b"901"):
            m, b = self.attempt("threejs", lambda p, t: t.submit(b"notes", video))
            self.assertEqual(m["validation"]["reason"], "invalid_video")
            self.assertEqual(b["mp4"], video)
            self.assertIn("probe.json", ZipFile(BytesIO(b["evidence"])).namelist())

    def test_no_blender_evidence(self):
        s = MockSandbox("blender")
        s.ops = []
        with self.assertRaisesRegex(Fault, "invalid_scene"):
            Tools(s, MockResearch(), Budget()).model(b"pass")

    def test_denials_crash_timeout(self):
        for action, reason in [
            (lambda p, t: t.model(b"pass"), "forbidden_tool"),
            (lambda p, t: t.observe("file:///private"), "forbidden_tool"),
            (lambda p, t: 1 / 0, "runner_fault"),
            (lambda p, t: setattr(t.budget, "seconds", 0), "timeout"),
        ]:
            m, _ = self.attempt("threejs", action)
            self.assertEqual(m["validation"]["reason"], reason)
            self.assertEqual(
                m["events"][-1]["state"],
                "interrupted" if reason == "runner_fault" else "failed",
            )
        with self.assertRaisesRegex(Fault, "cancelled"):
            self.attempt("threejs", lambda p, t: t.budget.cancel.set())

    def test_no_reused_assets_or_extra_paths(self):
        with self.assertRaises(Fault):
            unpack(pack({"../unrelated": b"x"}), {"rickshaw.mp4"})

    def test_video_timeline(self):
        self.assertTrue(valid_video(probe(), POLICY))
        for change in (
            lambda p: p.update(decode_errors=True),
            lambda p: p["frames"][400].update(pts_time="14.8"),
            lambda p: p["frames"][-1].update(duration_time="0.099"),
            lambda p: p["streams"].append({"codec_type": "audio"}),
            lambda p: p["streams"][0].update(avg_frame_rate="0/0"),
            lambda p: p["streams"][0].update(codec_name="av1"),
        ):
            data = probe()
            change(data)
            self.assertFalse(valid_video(data, POLICY))

    def test_counters(self):
        t = Tools(MockSandbox("threejs"), MockResearch(), Budget())
        t.usage("1", EXAMPLE["usage"], "cumulative")
        u = deepcopy(EXAMPLE["usage"])
        u["reasoning_tokens"]["count"] = 0
        t.usage("2", u, "cumulative")
        self.assertEqual(aggregate(list(t.calls.values())), u)
        with self.assertRaises(Fault):
            t.usage("3", u)
        t = Tools(MockSandbox("threejs"), MockResearch(), Budget())
        t.usage("1", u)
        t.usage("1", u)
        self.assertEqual(len(t.calls), 1)
        with self.assertRaises(Fault):
            t.usage("1", EXAMPLE["usage"])
        u["reasoning_tokens"] = dict(count=None, missing="unsupported")
        t.usage("2", u)
        self.assertEqual(
            aggregate(list(t.calls.values()))["reasoning_tokens"]["missing"], "partial"
        )
