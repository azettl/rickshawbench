"""Validate completed public records before they enter the benchmark history."""

from datetime import datetime
from pathlib import Path
import json
import sqlite3

from jsonschema import Draft202012Validator

from .revisions import ROOT, encode, provenance, read_json, verify
from .usage import check_usage

SCHEMA = read_json(ROOT / "schema/attempt-v1.json")
Draft202012Validator.check_schema(SCHEMA)
VALIDATOR = Draft202012Validator(SCHEMA)
INFRA = {"provider_outage", "runner_fault", "capture_fault"}
TERMINAL = {
    "qualified": [("queued", "running", "submitted")],
    "failed": [("queued", "running"), ("queued", "running", "submitted")],
    "interrupted": [("queued",), ("queued", "running"), ("queued", "running", "submitted")],
}


def validate(attempt: dict, root: Path = ROOT) -> None:
    VALIDATOR.validate(attempt)
    check_usage(attempt["usage"])
    settings = attempt["model"]["settings"]
    if (settings["seed"] is None) != (settings["seed_missing"] is not None):
        raise ValueError("Provide either the seed or its missing reason")
    p = attempt["prompt"]
    index = verify(p["release"], root)
    if p["city"] not in index["spec"]["cities"]:
        raise ValueError("Unknown city")
    if p != provenance(index, p["city"], p["track"]):
        raise ValueError("Prompt provenance does not match the release")
    policy = read_json(root / "policies" / (p["policy"] + ".json"))
    if policy.get("capture") == "orbit-1" and attempt["validation"]["version"] != "1.2":
        raise ValueError("Unexpected rotation validator")
    if attempt["repeat"] > policy["repeats"]:
        raise ValueError("Repeat outside the registered plan")

    events = attempt["events"]
    state = events[-1]["state"]
    if tuple(e["state"] for e in events[:-1]) not in TERMINAL.get(state, ()):
        raise ValueError("Invalid lifecycle")
    times = [datetime.fromisoformat(e["at"]) for e in events]
    if times != sorted(times):
        raise ValueError("Events out of order")
    run_end = times[-2] if events[-2]["state"] == "submitted" else times[-1]
    elapsed = int((run_end - times[1]).total_seconds() * 1000)
    if elapsed != attempt["duration_ms"]:
        raise ValueError("Duration must exclude queue and validation time")
    reason = attempt["validation"]["reason"]
    if (state == "qualified") != (reason is None) or (state == "interrupted") != (reason in INFRA):
        raise ValueError("Inconsistent terminal reason")
    if attempt["replaces"] is None:
        if attempt["retry_reason"] is not None:
            raise ValueError("Unexpected retry reason")
    elif attempt["retry_reason"] not in INFRA or attempt["replaces"] == attempt["attempt_id"]:
        raise ValueError("Invalid replacement")

    env = attempt["environment"]
    blender = p["track"] == "blender"
    if blender != (env["blender"] is not None) or blender != ("blender" in env["tools"]):
        raise ValueError("Toolchain does not match the track")
    if not blender and attempt["evidence"]["blender_operations"]:
        raise ValueError("Blender activity in procedural track")
    kinds = [a["kind"] for a in attempt["artifacts"]]
    if len(set(kinds)) != len(kinds):
        raise ValueError("Duplicate artifact kind")
    if state == "qualified":
        needed = {"source", "readme", "rights", "mp4"}
        if blender:
            needed.update({"blend", "glb"})
            if attempt["evidence"]["blender_operations"] == 0:
                raise ValueError("Missing Blender evidence")
        if (not needed.issubset(kinds) or attempt["evidence"]["research_sources"] < policy["minimum_independent_sources"]
                or elapsed > policy["time_limit_seconds"] * 1000):
            raise ValueError("Incomplete or over-time qualified attempt")


def record(db: sqlite3.Connection, attempt: dict) -> bool:
    """Append once. Identical replay is safe. Every retry gets a fresh ID."""
    validate(attempt)
    key = attempt["attempt_id"]
    data = encode(attempt)
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS attempts (
            id TEXT PRIMARY KEY, slot TEXT NOT NULL, predecessor TEXT UNIQUE,
            data BLOB NOT NULL)""")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS one_original
                      ON attempts(slot) WHERE predecessor IS NULL""")
        row = db.execute("SELECT data FROM attempts WHERE id=?", (key,)).fetchone()
        if row:
            if row[0] != data:
                raise ValueError("Conflicting attempt ID")
            return False
        if prior := attempt["replaces"]:
            row = db.execute("SELECT data FROM attempts WHERE id=?", (prior,)).fetchone()
            if not row:
                raise ValueError("Missing predecessor")
            old = json.loads(row[0])
            if (old["replaces"] or old["validation"]["reason"] != attempt["retry_reason"]
                    or old["events"][-1]["at"] > attempt["events"][0]["at"]
                    or any(old[k] != attempt[k] for k in
                           ("slot_id", "repeat", "model", "environment", "prompt"))):
                raise ValueError("Ineligible infrastructure retry")
        db.execute("INSERT INTO attempts VALUES (?, ?, ?, ?)",
                   (key, attempt["slot_id"], attempt["replaces"], data))
    return True
