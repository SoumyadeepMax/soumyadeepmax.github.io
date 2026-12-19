"""Publish queued Dailymotion videos whose time has come (GitHub Actions; stdlib + gh).
dmqueue/<project>.json: {"project","due","asset","title","description","tags"} -> dmposted/<project>.json. Secrets never printed."""
import json, os, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import dm_core as dm
from assets import release_asset

now = datetime.now(timezone.utc)
Path("dmposted").mkdir(exist_ok=True)
due = [(json.loads(f.read_text(encoding="utf-8")), f) for f in sorted(Path("dmqueue").glob("*.json"))]
due = [(q, f) for q, f in due if datetime.fromisoformat(q["due"]) <= now]
if due:
    tok = dm.token(os.environ["DM_KEY"], os.environ["DM_SECRET"])
for q, f in due:
    print(f"Posting {q['project']} (due {q['due']})", flush=True)
    try:
        with tempfile.TemporaryDirectory() as td:
            r = subprocess.run(["gh", "release", "download", "reels-queue", "-p", q["asset"], "-D", td, "--repo", os.environ["REPO"]])
            if r.returncode:
                raise RuntimeError("video file missing from release")
            vid, link = dm.post(tok, os.environ["DM_PROFILE"], Path(td, q["asset"]), q)
    except Exception as e:
        q["failures"] = q.get("failures", 0) + 1
        print(f"  failed ({q['failures']}): {e}", flush=True)
        if q["failures"] >= 3:
            Path("dmposted", f.name).write_text(json.dumps({"status": "failed", "error": str(e), "due": q["due"]}, indent=2))
            f.unlink(); release_asset(q["asset"])
        else:
            f.write_text(json.dumps(q, indent=2, ensure_ascii=False), encoding="utf-8")
        continue
    Path("dmposted", f.name).write_text(json.dumps({"status": "posted", "id": vid, "permalink": link, "due": q["due"],
                                                    "posted": datetime.now(timezone.utc).isoformat()}, indent=2))
    f.unlink()
    release_asset(q["asset"])
    print(f"  posted: {link}", flush=True)
