import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import Request, urlopen

from benchmark.pilot_tools import bridge, PilotTools, text, image


class ImageOrder(unittest.TestCase):
    def test_only_image_results_are_reordered(self):
        tools = SimpleNamespace(
            sandbox=SimpleNamespace(track="threejs", orbit=True),
            budget=SimpleNamespace(started=time.monotonic(), seconds=120),
        )
        blocks = [text({"source": "fixture"}), image(b"one"), text("meta"), image(b"two")]
        for opts in ({}, {"image_first": True}):
            with patch.object(PilotTools, "call", side_effect=lambda *args: list(blocks)), bridge(tools, **opts) as url:
                for name in ("observe", "inspect", "search"):
                    body = dict(jsonrpc="2.0", id=1, method="tools/call",
                                params=dict(name=name, arguments={}))
                    req = Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
                    with urlopen(req, timeout=4) as response:
                        parts = json.load(response)["result"]["content"]
                    order = [1, 3, 0, 2] if opts and name != "search" else [0, 1, 2, 3]
                    self.assertEqual(parts[:-1], [blocks[k] for k in order])
                    self.assertIn("seconds_left", json.loads(parts[-1]["text"]))
                    self.assertEqual(len(blocks), 4)

