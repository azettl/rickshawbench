"""One trusted adapter per attempt. Generated programs run only through Sandbox."""

import json
from datetime import datetime, timezone
from typing import Protocol
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator

from .attempts import INFRA, SCHEMA, validate
from .film import valid_video, valid_orbit
from .isolation import Budget, Fault, pack
from .revisions import ROOT, digest, encode, provenance, read_json, resolve, verify
from .usage import aggregate

USAGE = Draft202012Validator({"$defs": SCHEMA["$defs"], "$ref": "#/$defs/usage"})


class Agent(Protocol):
    model: dict

    def solve(self, prompt: bytes, tools: "Tools") -> None: ...


class Research(Protocol):
    """Trusted, read-only broker. Returns independent publisher ID and observation."""

    def search(self, query: str, budget: Budget) -> list[str]: ...

    def observe(self, url: str, budget: Budget) -> tuple[str, bytes]: ...


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Tools:
    def __init__(self, sandbox, research, budget):
        self.sandbox = sandbox
        self.research = research
        self.budget = budget
        self.results = set()
        self.sources = {}
        self.calls = {}
        self.mode = None
        self.files = {}
        self.private = {}
        self.ops = 0
        self.scene = {}
        self.forbidden = False
        self.submitted = None

    def active(self):
        self.budget.check()
        if self.submitted:
            raise Fault("runner_fault")

    def deny(self):
        self.forbidden = True
        self.sandbox.log.append({"tool": "denied"})
        raise Fault("forbidden_tool")

    def search(self, query):
        self.active()
        urls = self.research.search(query, self.budget)
        self.results.update(urls)
        self.sandbox.log.append({"tool": "search", "results": len(urls)})
        return urls

    def observe(self, url):
        self.active()
        u = urlsplit(url)
        if (
            url not in self.results
            or u.scheme != "https"
            or not u.hostname
            or u.username is not None
            or u.port
            or u.fragment
        ):
            self.deny()
        publisher, body = self.research.observe(url, self.budget)
        if not publisher or not body:
            raise Fault("missing_output")
        self.sources[url] = publisher
        self.sandbox.log.append(
            {"tool": "web", "url": url, "publisher": publisher, "sha256": digest(body)}
        )
        return body

    def usage(self, call_id, usage, mode="delta"):
        # A provider either reports disjoint calls or replaces a cumulative snapshot.
        USAGE.validate(usage)
        if mode not in ("delta", "cumulative") or self.mode not in (None, mode):
            raise Fault("runner_fault")
        self.mode = mode
        key = call_id if mode == "delta" else "snapshot"
        if mode == "delta" and key in self.calls and self.calls[key] != usage:
            raise Fault("runner_fault")
        next_calls = {**self.calls, key: json.loads(encode(usage))}
        aggregate(list(next_calls.values()))
        self.calls = next_calls

    def model(self, script: bytes):
        self.active()
        if self.sandbox.track != "blender":
            self.deny()
        self.ops = 0
        self.scene.clear()
        self.private.pop("film.json", None)
        self.private.pop("model.json", None)
        self.private.pop("operations.json", None)
        for key in ("blend", "glb"):
            self.files.pop(key, None)
        self.private["model.py"] = script
        built = self.sandbox.run("model", {"model.py": script}, self.budget)
        self.private["operations.json"] = built["operations.json"]
        self.files["blend"] = built["rickshaw.blend"]
        updates = json.loads(built["operations.json"])["updates"]
        self.ops = sum(bool(x["geometry"] or x["transform"]) for x in updates)
        if not self.ops:
            raise Fault("invalid_scene")
        out = self.sandbox.run(
            "export", {"rickshaw.blend": self.files["blend"]}, self.budget
        )
        self.files["glb"] = self.scene["rickshaw.glb"] = out["rickshaw.glb"]
        self.scene["capture.json"] = self.private["model.json"] = out["model.json"]
        return json.loads(out["model.json"])

    def capture(self, source: bytes):
        self.active()
        if self.sandbox.track == "blender" and not self.ops:
            raise Fault("missing_output")
        self.scene["scene.js"] = source
        self.scene.setdefault("capture.json", encode({"blender": False}))
        self.private.pop("film.json", None)
        output = self.sandbox.run("capture", dict(self.scene), self.budget)
        self.files["mp4"] = output["rickshaw.mp4"]
        self.recorded = digest(self.files["mp4"])
        self.private["film.json"] = output["film.json"]
        return json.loads(output["film.json"])["inspection"]

    def inspect(self):
        self.active()
        if not self.files.get("mp4"):
            raise Fault("missing_output")
        return json.loads(
            self.sandbox.run(
                "inspect", {"rickshaw.mp4": self.files["mp4"]}, self.budget
            )["probe.json"]
        )

    def submit(self, readme: bytes, video: bytes | None = None):
        self.active()
        self.submitted = utc()
        self.files["readme"] = readme
        if video is not None:
            if getattr(self.sandbox, "orbit", False):
                self.deny()
            self.files["mp4"] = video
        self.budget.check()

    def archive(self):
        if not self.scene.get("scene.js"):
            return
        files = {
            "scene/" + name: data
            for name, data in {**self.sandbox.runtime, **self.scene}.items()
        }
        if self.files.get("readme"):
            files["README.md"] = self.files["readme"]
        if self.private.get("model.py"):
            files["model.py"] = self.private["model.py"]
        self.files["source"] = pack(files)
        for k, path in [("blend", "rickshaw.blend"), ("mp4", "rickshaw.mp4")]:
            if k in self.files:
                files[path] = self.files[k]
        entries = []
        for path, blob in sorted(files.items()):
            dep = path.startswith("scene/vendor/")
            harness = path in (
                "scene/capture.js",
                "scene/index.html",
                "scene/capture.json",
            )
            harness = harness or (path == "rickshaw.mp4" and getattr(self.sandbox, "orbit", False))
            entries.append(
                dict(
                    path=path,
                    sha256=digest(blob),
                    origin="dependency" if dep else "original",
                    author="three"
                    if dep
                    else "RickshawBench"
                    if harness
                    else "submission",
                    version=self.sandbox.environment["threejs"] if dep else "1.0",
                    source="npm:three" if dep else "runner" if harness else "attempt",
                    license="MIT" if dep else "pending review",
                    notice="scene/vendor/LICENSE" if dep else None,
                )
            )
        self.files["rights"] = encode(
            dict(files=entries, observation_only=sorted(self.sources), reviewed=False)
        )

    def check(self, policy):
        if not self.files.get("mp4"):
            raise Fault("missing_output")
        try:
            probe = self.sandbox.run(
                "inspect",
                {"rickshaw.mp4": self.files["mp4"]},
                Budget(180, self.budget.cancel),
            )
        except Fault as e:
            if str(e) == "timeout":
                raise Fault("runner_fault") from e
            raise
        self.private.update(probe)
        valid = valid_video(json.loads(probe["probe.json"]), policy["video"])
        if policy.get("capture") == "orbit-1" and (
            not valid or not valid_orbit(json.loads(self.private.get("film.json", b"{}")))
        ):
            raise Fault("capture_fault")
        if not valid:
            raise Fault("invalid_video")
        if (
            not self.files.get("readme")
            or "film.json" not in self.private
            or not self.scene.get("scene.js")
        ):
            raise Fault("missing_output")
        if len(set(self.sources.values())) < policy["minimum_independent_sources"]:
            raise Fault("missing_output")
        if any(url.encode() not in self.files["readme"] for url in self.sources):
            raise Fault("missing_output")
        if self.sandbox.track == "blender" and (
            not self.ops or not self.files.get("glb")
        ):
            raise Fault("invalid_scene")
        if self.recorded != digest(self.files["mp4"]):
            raise Fault("invalid_video")


def execute(job, agent: Agent, sandbox, research: Research, cancel):
    index = verify(job["release"])
    prompt = provenance(index, job["city"], job["track"])
    task = resolve(index["spec"])[job["city"] + "/" + job["track"] + ".txt"]
    policy = read_json(ROOT / "policies" / (prompt["policy"] + ".json"))
    if (
        bool(getattr(sandbox, "orbit", False)) != (policy.get("capture") == "orbit-1")
        or job["model"] != agent.model
        or job["track"] != sandbox.track
        or job["sha256"] != prompt["sha256"]
        or job["content"].encode() != task
        or job["environment"] != sandbox.environment
    ):
        raise ValueError("Unregistered adapter or modified input")
    events = [dict(state="queued", at=job["queued"]), dict(state="running", at=utc())]
    tools = Tools(sandbox, research, Budget(policy["time_limit_seconds"], cancel))
    reason = None
    try:
        tools.budget.check()
        agent.solve(task, tools)
        tools.budget.check()
        if tools.forbidden:
            raise Fault("forbidden_tool")
        if not tools.submitted:
            raise Fault("missing_output")
        events.append(dict(state="submitted", at=tools.submitted))
        tools.check(policy)
    except Fault as e:
        if str(e) == "cancelled":
            raise
        reason = str(e)
    except Exception:
        reason = "runner_fault"
    if tools.forbidden:
        reason = "forbidden_tool"
    state = "interrupted" if reason in INFRA else "failed" if reason else "qualified"
    events.append(dict(state=state, at=utc()))
    end = events[2]["at"]
    elapsed = int(
        (
            datetime.fromisoformat(end) - datetime.fromisoformat(events[1]["at"])
        ).total_seconds()
        * 1000
    )
    tools.archive()
    logs = encode(sandbox.log)
    blobs = {k: v for k, v in tools.files.items() if v}
    manifest = dict(
        schema_version=1,
        attempt_id=job["attempt"],
        slot_id=job["slot"],
        repeat=job["repeat"],
        replaces=job["predecessor"],
        retry_reason=job["retry_reason"],
        prompt=prompt,
        model=job["model"],
        environment=sandbox.environment,
        events=events,
        duration_ms=elapsed,
        usage=aggregate(list(tools.calls.values())),
        artifacts=[
            dict(kind=k, bytes=len(v), sha256=digest(v))
            for k, v in sorted(blobs.items())
        ],
        validation=dict(version="1.2" if policy.get("capture") == "orbit-1" else "1.0", reason=reason),
        evidence=dict(
            blender_operations=tools.ops,
            research_sources=len(set(tools.sources.values())),
            tool_log_sha256=digest(logs),
        ),
    )
    validate(manifest)
    blobs["evidence"] = pack({**tools.private, "tools.json": logs})
    return manifest, blobs
