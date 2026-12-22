from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

from jsonschema import ValidationError

from benchmark.attempts import record, validate
from benchmark.revisions import ROOT, TRACKS, plan, publish, read_json, verify
from benchmark.usage import aggregate, total_tokens


def example(track="threejs", status="qualified"):
    return read_json(ROOT / "fixtures" / f"{track}-{status}.json")


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.initial = verify("1.0")
        self.city = next(iter(self.initial["spec"]["cities"]))

    def test_exact_approved_prompts(self):
        self.assertEqual(self.initial["prompts"], {
            f"{self.city}/threejs.txt": "02a90070bdbb38f455c0ddea06f819fc136b249b167c7eeb3c4b48ea7fcdcddb",
            f"{self.city}/blender.txt": "02b211466dcd3cc5ee45e7c20dbc903e00a58a596f7b12012fd44d77efb62546",
        })
        prompts = [(ROOT / f"releases/1.0/{t}.txt").read_text() for t in TRACKS]
        self.assertEqual(*(p.rsplit("\n\n", 1)[0] for p in prompts))

    def test_release_refuses_overwrite_and_detects_source_or_render_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "protocol"
            shutil.copytree(ROOT, root)
            with self.assertRaises(FileExistsError):
                publish(self.initial["spec"], root)
            for name in ("prompts/master/1.0.txt", "releases/1.0/blender.txt",
                         "policies/1.0.md", "prompts/tracks/threejs-1.0.txt"):
                path = root / name
                original = path.read_bytes()
                path.write_bytes(original + b"change\n")
                with self.assertRaises(ValueError):
                    verify("1.0", root)
                path.write_bytes(original)

    def test_catalog_only_city_substitution(self):
        from benchmark.revisions import resolve, templates
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "protocol"
            shutil.copytree(ROOT, root)
            spec = verify("1.1", root)["spec"]
            meta = root / f"prompts/cities/{self.city}/1.0.json"
            target = root / "prompts/cities/second/1.0.json"
            target.parent.mkdir()
            import json
            target.write_text(json.dumps(dict(read_json(meta), city="Second City", country="Example")))
            spec["cities"]["second"] = "1.0"
            for track in TRACKS:
                generic = templates(spec, root)[track+".txt"]
                self.assertEqual(generic.count(b"{city}"), 1)
                self.assertEqual(resolve(spec, root)[f"second/{track}.txt"],
                                 generic.replace(b"{city}", b"Second City, Example"))

    def test_scope_and_unavailability(self):
        previous = deepcopy(self.initial)
        previous["spec"]["cities"]["other"] = "1.0"
        for track in TRACKS:
            previous["prompts"][f"other/{track}.txt"] = "0" * 64
        conf = {"active": True, "retired": False}
        self.assertEqual(plan(previous, previous, conf, 3), [])
        new = deepcopy(previous)
        new["spec"]["cities"][self.city] = "1.1"
        slots = plan(previous, new, conf, 3)
        self.assertEqual(len(slots), 12)
        self.assertEqual({s["prompt"]["city"] for s in slots}, {self.city})
        self.assertEqual(sum(s["status"] == "unavailable" for s in slots), 6)
        for key in ["master", "policy", "tracks"]:
            new = deepcopy(previous)
            if key == "tracks":
                new["spec"]["tracks"]["blender"] = "1.1"
            else:
                new["spec"][key] = "1.1"
            self.assertEqual(len(plan(previous, new, conf, 3)), 24)
        self.assertEqual(len(plan(None, self.initial, {"one": True}, 3)), 6)

    def test_rejects_bad_revision_and_unrelated_vehicles(self):
        with self.assertRaises(ValueError):
            verify("../1.0")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "protocol"
            shutil.copytree(ROOT, root)
            meta = root / f"prompts/cities/{self.city}/1.0.json"
            meta.write_text(meta.read_text().replace("passenger-rickshaw", "private-car"))
            with self.assertRaises(ValueError):
                verify("1.0", root)


class UsageTests(unittest.TestCase):
    def test_included_and_additional_reasoning(self):
        self.assertEqual(total_tokens(example("blender")["usage"]), 4500)
        self.assertEqual(total_tokens(example()["usage"]), 5000)

    def test_unreported_is_not_zero(self):
        u = example()["usage"]
        u["output_includes_reasoning"] = None
        self.assertIsNone(total_tokens(u))
        u["reasoning_tokens"] = {"count": 0, "missing": None}
        self.assertEqual(total_tokens(u), 4500)
        u["reasoning_tokens"] = {"count": None, "missing": "unsupported"}
        self.assertIsNone(total_tokens(u))
        u["output_includes_reasoning"] = True
        self.assertEqual(total_tokens(u), 4500)
        self.assertIsNone(total_tokens(aggregate([])))

    def test_partial_and_disjoint_calls(self):
        u = example()["usage"]
        self.assertEqual(total_tokens(aggregate([u, u])), 10000)
        v = deepcopy(u)
        v["reasoning_tokens"] = {"count": None, "missing": "unreported"}
        result = aggregate([u, v])
        self.assertEqual(result["reasoning_tokens"], {"count": None, "missing": "partial"})
        self.assertIsNone(total_tokens(result))
        v["output_includes_reasoning"] = True
        with self.assertRaises(ValueError):
            aggregate([u, v])

    def test_impossible_counters(self):
        u = example("blender")["usage"]
        u["reasoning_tokens"]["count"] = 1501
        with self.assertRaises(ValueError):
            total_tokens(u)
        u["reasoning_tokens"]["count"] = None
        with self.assertRaises(ValueError):
            total_tokens(u)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_both_tracks_all_outcomes(self):
        for track in TRACKS:
            for outcome in ("qualified", "failed", "interrupted"):
                attempt = example(track, outcome)
                self.assertEqual(attempt["events"][-1]["state"], outcome)
                self.assertTrue(record(self.db, attempt))
                self.assertFalse(record(self.db, attempt))

    def test_reject_unknown_fields(self):
        for field in ("api_key", "reasoning_text", "logs", "price"):
            data = example()
            data["usage"][field] = "forbidden"
            with self.assertRaises(ValidationError):
                validate(data)

    def test_reject_conflicting_id_and_slot(self):
        a = example()
        record(self.db, a)
        a["model"]["snapshot"] = "other"
        with self.assertRaises(ValueError):
            record(self.db, a)
        a["attempt_id"] = "duplicate-slot"
        with self.assertRaises(sqlite3.IntegrityError):
            record(self.db, a)

    def test_invalid_claims(self):
        for keys, value in [(("prompt", "sha256"), "0"*64), (("prompt", "city"), "missing"),
                            (("evidence", "research_sources"), 1), (("duration_ms",), 5),
                            (("validation", "reason"), "timeout"), (("artifacts",), []),
                            (("evidence", "blender_operations"), 0), (("repeat",), 4),
                            (("environment", "blender"), None), (("events", 1, "state"), "queued")]:
            with self.subTest(keys=keys):
                a = example("blender")
                parent = a
                for field in keys[:-1]:
                    parent = parent[field]
                parent[keys[-1]] = value
                with self.assertRaises((ValueError, ValidationError)):
                    validate(a)

    def test_replacement_history(self):
        prior = example(status="interrupted")
        record(self.db, prior)
        replacement = deepcopy(prior)
        replacement.update(replaces=prior["attempt_id"], attempt_id="replacement",
                           retry_reason="runner_fault")
        for e in replacement["events"]:
            e["at"] = (datetime.fromisoformat(e["at"]) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        other = deepcopy(replacement)
        other["model"]["agent"] = "new-agent"
        with self.assertRaises(ValueError):
            record(self.db, other)
        self.assertTrue(record(self.db, replacement))
        replacement.update(replaces="replacement", attempt_id="second")
        with self.assertRaises(ValueError):
            record(self.db, replacement)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 2)

    def test_model_failure_cannot_be_replaced(self):
        failed = example(status="failed")
        record(self.db, failed)
        failed.update(replaces=failed["attempt_id"], attempt_id="replacement",
                      retry_reason="invalid_video")
        with self.assertRaises(ValueError):
            record(self.db, failed)
