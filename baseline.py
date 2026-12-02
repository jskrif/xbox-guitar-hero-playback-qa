"""Check the complete published suite, then analyze one game's verified recordings."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen


REPO = "jskrif/xbox-guitar-hero-playback-qa"
BASE = Path(__file__).resolve().parent


def request(url):
    return urlopen(Request(url, headers={"User-Agent": "Xbox-playback-QA"}), timeout=90)


def api(url):
    return json.load(request("https://api.github.com/repos/" + REPO + url))


def required_inputs():
    with (BASE / "cases.csv").open(newline="") as stream:
        cases = list(csv.DictReader(stream))
    assert len(cases) == 90 and len({c["id"] for c in cases}) == 90
    return {(c["id"], condition): c for c in cases for condition in ("cold", "warm")}


def validate_manifest(manifest, assets):
    required = required_inputs()
    if "difficulty" in manifest:
        if manifest["difficulty"]!="Expert":
            raise ValueError("Unknown baseline difficulty scope")
        required={key:row for key,row in required.items() if row["difficulty"]=="Expert"}
    if manifest.get("format") != 1 or manifest.get("complete") is not True:
        raise ValueError("A completed NAS baseline manifest is required")
    recorded = set()
    unique_hashes = set()
    for row in manifest["takes"]:
        key = row["case"], row["condition"]
        if key not in required or key in recorded:
            raise ValueError("Unexpected or duplicate case: " + str(key))
        expected = key[0] + "-" + key[1] + ".mp4"
        if row["asset"] != expected or row.get("scored") is not True or row.get("source") != "twitch":
            raise ValueError("Missing gameplay or recording provenance: " + expected)
        if not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) or row["sha256"] in unique_hashes:
            raise ValueError("Missing or reused media checksum: " + expected)
        asset = assets[expected]
        if asset["size"] != row["bytes"] or row["bytes"] <= 0:
            raise ValueError("Media length mismatch: " + expected)
        if asset.get("digest") and asset["digest"] != "sha256:" + row["sha256"]:
            raise ValueError("Release asset checksum mismatch: " + expected)
        unique_hashes.add(row["sha256"])
        recorded.add(key)
    if recorded != set(required):
        raise ValueError(f"Baseline incomplete: {len(recorded)}/{len(required)} cold/warm takes")
    return required


def release_data(tag):
    if not re.fullmatch(r"baseline-[a-z0-9-]{1,48}", tag):
        raise ValueError("Expected a named baseline release")
    release = api("/releases/tags/" + tag)
    if release["draft"]:
        raise ValueError("Baseline release is still being staged")
    assets = {}
    page = 1
    while True:
        batch = api(f"/releases/{int(release['id'])}/assets?per_page=100&page={page}")
        assets.update({a["name"]: a for a in batch})
        if len(batch) < 100:
            break
        page += 1
    with request(assets["manifest.json"]["browser_download_url"]) as response:
        manifest = json.load(response)
    cases = validate_manifest(manifest, assets)
    return manifest, assets, cases


def download(asset, path, sha):
    digest = hashlib.sha256()
    with request(asset["browser_download_url"]) as src, path.open("wb") as dst:
        while block := src.read(1024 * 1024):
            dst.write(block)
            digest.update(block)
    if digest.hexdigest() != sha or path.stat().st_size != asset["size"]:
        raise IOError("Downloaded file does not match its NAS receipt")


def main():
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("tag")
    cmd.add_argument("--title")
    cmd.add_argument("--output", type=Path, default=Path("out"))
    args = cmd.parse_args()
    manifest, assets, cases = release_data(args.tag)
    if not args.title:
        print(f"Validated {len(manifest['takes'])} source recordings")
        return
    selected = [take for take in manifest["takes"] if cases[take["case"], take["condition"]]["title_id"] == args.title]
    if not selected:
        raise ValueError("Unknown title")
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        media = Path(temp) / "source.mp4"
        for take in selected:
            asset = assets[take["asset"]]
            download(asset, media, take["sha256"])
            out = args.output / Path(take["asset"]).stem
            out.mkdir(exist_ok=True)
            subprocess.run([sys.executable, str(BASE / "analyze_capture.py"), str(media), "--output", str(out)], check=True)
            (out / "source.json").write_text(json.dumps({**take, "url":asset["browser_download_url"]}, indent=2))
            media.unlink()
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            out.write(f"Checked {len(selected)} NAS-verified clips for {args.title}. Review candidate events against the source before filing defects.\n")


if __name__ == "__main__":
    main()
