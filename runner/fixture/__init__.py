"""Synthetic, unranked local adapter. No model or internet access."""

import json
from pathlib import Path

from benchmark.isolation import Fault
from benchmark.revisions import ROOT, read_json

from .shape import shapes

HERE = Path(__file__).parent
EXAMPLE = read_json(ROOT / "fixtures/blender-qualified.json")
SOURCES = {
    "https://side.test/vehicle": ("fixture-side", b"synthetic side observation"),
    "https://front.test/vehicle": ("fixture-front", b"synthetic front observation"),
}


class MockResearch:
    def search(self, query, budget):
        budget.check()
        return list(SOURCES)

    def observe(self, url, budget):
        budget.check()
        if url not in SOURCES:
            raise Fault("forbidden_tool")
        return SOURCES[url]


class Fixture:
    model = EXAMPLE["model"]

    def solve(self, prompt, tools):
        for url in tools.search("passenger rickshaw"):
            tools.observe(url)
        tools.usage("first", EXAMPLE["usage"])
        parts = shapes()
        if b"Track 2" in prompt:
            tools.model(
                ("PARTS=" + repr(parts) + "\n").encode()
                + (HERE / "model.py").read_bytes()
            )
            parts = []
        source = ("const PARTS=" + json.dumps(parts) + ";\n").encode() + (
            HERE / "scene.js"
        ).read_bytes()
        if getattr(tools.sandbox, "orbit", False):
            source = source.split(b"if (!floor)")[0] + b"}"
        tools.capture(source)
        probe = tools.inspect()
        tools.usage("second", EXAMPLE["usage"])
        tools.submit(
            (
                """# Synthetic pipeline check

Run `python -m http.server 8080 --bind 127.0.0.1` in the extracted source directory.
Open http://127.0.0.1:8080/scene/ with WebGL 2 enabled.
The scene includes a browser entry point. The black and yellow body uses simple
primitives to exercise wheels, cabin geometry and glass. It is intentionally stylized.
Three.js 0.188.0 is bundled with its MIT notice. All research and usage are synthetic.
Side reference (seat layout) https://side.test/vehicle
Front reference (trim) https://front.test/vehicle
Decoded frames: """
                + str(len(probe["frames"]))
                + "\n"
            ).encode()
        )
