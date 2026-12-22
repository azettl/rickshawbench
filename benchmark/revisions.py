"""Resolve approved inputs, archive exact prompts, and preview re-evaluation scope."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "protocol"
TRACKS = ("threejs", "blender")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def encode(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def version(value: str) -> str:
    if not re.fullmatch(r"[1-9][0-9]*\.(0|[1-9][0-9]*)", value):
        raise ValueError(f"Bad revision {value!r}")
    return value


def slug(value: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9-]*", value):
        raise ValueError(f"Bad city key {value!r}")
    return value


def component(root: Path, name: str) -> str:
    data = (root / "prompts" / name).read_bytes()
    text = data.decode()
    if not text.strip() or text != text.strip() + "\n" or "\r" in text:
        raise ValueError(f"Expected UTF-8, LF, and one trailing newline in {name}")
    return text


def templates(spec: dict, root: Path = ROOT) -> dict[str, bytes]:
    brief = component(root, "brief.txt")
    master = component(root, f"master/{version(spec['master'])}.txt")
    if set(spec["tracks"]) != set(TRACKS) or not spec["cities"]:
        raise ValueError("A ranked release requires both tracks and at least one city")
    files = {}
    for track in TRACKS:
        rev = version(spec["tracks"][track])
        tools = component(root, f"tracks/{track}-{rev}.txt")
        text = "\n".join((brief, master, tools))
        if text.count("{city}") != 1 or brief.count("{city}") != 1:
            raise ValueError("Expected one {city} placeholder in the brief")
        files[f"{track}.txt"] = text.encode()
    return files


def place(city: str, revision: str, root: Path = ROOT) -> str:
    meta = read_json(root / "prompts/cities" / slug(city) / f"{version(revision)}.json")
    if (meta["category"] != "passenger-rickshaw" or
            meta["vehicle"] not in component(root, "brief.txt")):
        raise ValueError("Expected a reviewed passenger rickshaw brief")
    parts = [meta["city"], meta["country"]]
    if not all(isinstance(v, str) and v and v == v.strip() and v.isprintable()
               and not any(c in v for c in "{}") for v in parts):
        raise ValueError("Invalid city catalog entry")
    return ", ".join(parts)


def resolve(spec: dict, root: Path = ROOT) -> dict[str, bytes]:
    """Substitute only at delivery. Resolved bytes are checked against the release."""
    generic = templates(spec, root)
    return {f"{city}/{file}": text.replace(b"{city}", place(city, rev, root).encode())
            for city, rev in spec["cities"].items() for file, text in generic.items()}


def release_files(spec: dict, root: Path = ROOT) -> dict[str, bytes]:
    version(spec["release"])
    if not spec["change"].strip() or not spec["published_at"].endswith("Z"):
        raise ValueError("Give a change note and UTC publication time")
    datetime.fromisoformat(spec["published_at"])
    files = resolve(spec, root)
    sources = [root / "policies" / (version(spec["policy"]) + ".json"),
               root / "policies" / (spec["policy"] + ".md"),
               root / "prompts/master" / (spec["master"] + ".txt")]
    for track, rev in spec["tracks"].items():
        sources.append(root / f"prompts/tracks/{track}-{rev}.txt")
    for city, rev in spec["cities"].items():
        sources.append(root / f"prompts/cities/{city}/{rev}.json")
    index = {
        "spec": spec,
        "inputs": {str(p.relative_to(root)): digest(p.read_bytes()) for p in sources},
        "prompts": {key: digest(data) for key, data in files.items()},
    }
    # 1.0 and 1.1 were sealed with a digest of the first resolved paragraph.
    # Recompute the same evidence without maintaining per-city text files.
    for city, rev in spec["cities"].items():
        brief = component(root, "brief.txt").replace("{city}", place(city, rev, root))
        index["inputs"][f"prompts/cities/{city}/{rev}.txt"] = digest(brief.encode())
    files = templates(spec, root)
    files["index.json"] = encode(index)
    return files


def publish(spec: dict, root: Path = ROOT) -> Path:
    """Create a new local snapshot. Does not publish to a network or execute jobs."""
    files = release_files(spec, root)
    dest = root / "releases" / spec["release"]
    dest.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        path = dest / name
        path.parent.mkdir(exist_ok=True)
        with path.open("xb") as target:
            target.write(data)
    return dest


def verify(release: str, root: Path = ROOT) -> dict:
    dest = root / "releases" / version(release)
    index = read_json(dest / "index.json")
    if index["spec"]["release"] != release:
        raise ValueError("Mismatched release directory")
    for name, data in release_files(index["spec"], root).items():
        if (dest / name).read_bytes() != data:
            raise ValueError(f"Drift in release {release} at {name}")
    return index


def provenance(index: dict, city: str, track: str) -> dict:
    spec = index["spec"]
    return {
        "release": spec["release"], "master": spec["master"], "policy": spec["policy"],
        "city": city, "brief": spec["cities"][city], "track": track,
        "tools": spec["tracks"][track], "sha256": index["prompts"][f"{city}/{track}.txt"],
    }


def plan(previous: dict | None, current: dict, configurations: dict[str, bool],
         repeats: int) -> list[dict]:
    """Return prospective slots only. A city or protocol change refreshes both tracks."""
    if type(repeats) is not int or repeats < 1:
        raise ValueError("Positive repeat count required")
    old = previous["spec"] if previous else {}
    new = current["spec"]
    shared = any(old.get(k) != new[k] for k in ("master", "policy", "tracks"))
    slots = []
    for city, brief in sorted(new["cities"].items()):
        if not shared and old["cities"].get(city) == brief:
            continue
        for config, available in sorted(configurations.items()):
            for track in TRACKS:
                for repeat in range(1, repeats + 1):
                    slots.append({
                        "configuration": config, "repeat": repeat,
                        "prompt": provenance(current, city, track),
                        "status": "pending" if available else "unavailable",
                    })
    return slots
