"""Read-only checks for the pinned prompts and synthetic examples."""
import argparse
import sqlite3

from .attempts import record
from .revisions import ROOT, TRACKS, read_json, verify
from .usage import total_tokens


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "prompt"])
    parser.add_argument("--release", default="1.0")
    parser.add_argument("--city", default="pune")
    parser.add_argument("--track", choices=TRACKS, default="threejs")
    args = parser.parse_args()
    if args.command == "prompt":
        index = verify(args.release)
        key = f"{args.city}/{args.track}.txt"
        if key not in index["prompts"]:
            parser.error("Unknown city or track")
        import sys
        sys.stdout.buffer.write((ROOT / "releases" / args.release / key).read_bytes())
        return
    for folder in sorted((ROOT / "releases").iterdir()):
        if folder.is_dir():
            print(f"Release {folder.name}: {len(verify(folder.name)['prompts'])} verified prompts")
    db = sqlite3.connect(":memory:")
    try:
        for path in sorted((ROOT / "fixtures").glob("*.json")):
            fixture = read_json(path)
            record(db, fixture)
            total = total_tokens(fixture["usage"])
            print(f"{path.stem}: verified, synthetic tokens {total if total is not None else 'unknown'}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
