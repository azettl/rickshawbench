"""One expansion should create exactly one new set of slots."""
import unittest

from benchmark.revisions import ROOT, TRACKS, plan, place, read_json, resolve, verify


class CityExpansion(unittest.TestCase):
    def test_only_location_changes(self):
        old, new = verify("1.1"), verify("1.2")
        a, b = old["spec"], new["spec"]
        for field in ("policy", "master", "tracks"):
            self.assertEqual(a[field], b[field])
        self.assertLessEqual(old["inputs"].items(), new["inputs"].items())
        self.assertLessEqual(old["prompts"].items(), new["prompts"].items())
        city, = set(b["cities"]) - set(a["cities"])
        location = place(city, b["cities"][city]).encode()
        resolved = resolve(b)
        for track in TRACKS:
            file = track + ".txt"
            template = (ROOT / "releases" / a["release"] / file).read_bytes()
            self.assertEqual(template, (ROOT / "releases" / b["release"] / file).read_bytes())
            self.assertEqual(resolved[f"{city}/{file}"], template.replace(b"{city}", location))
        configs = dict(first=True, second=True)
        repeats = read_json(ROOT / "policies" / (b["policy"] + ".json"))["repeats"]
        slots = plan(old, new, configs, repeats)
        self.assertEqual(len(slots), 12)
        self.assertEqual(
            {(s["prompt"]["city"], s["configuration"], s["prompt"]["track"], s["repeat"]) for s in slots},
            {(city, c, t, n) for c in configs for t in TRACKS for n in range(1, repeats + 1)},
        )
        self.assertEqual(plan(new, new, configs, repeats), [])
