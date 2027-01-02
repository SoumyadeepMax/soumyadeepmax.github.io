"""Shared helper: delete a reels-queue release asset only when no queue (Instagram or YouTube) still needs it."""
import json, os, subprocess
from pathlib import Path


def still_needed(asset):
    for d in ("queue", "nqueue", "ytqueue", "thqueue", "bsqueue", "pinqueue", "dmqueue", "fbqueue"):
        for f in Path(d).glob("*.json"):
            if json.loads(f.read_text(encoding="utf-8")).get("asset") == asset:
                return True
    f = Path("fourthqueue.json")   # CatchThat videos the fourth channel still needs, kept until that file is deleted
    if f.exists() and any(v["asset"] == asset for v in json.loads(f.read_text(encoding="utf-8"))["videos"]):
        return True
    return False


def release_asset(asset):
    if asset and not still_needed(asset):
        subprocess.run(["gh", "release", "delete-asset", "reels-queue", asset, "--repo", os.environ["REPO"], "-y"])
