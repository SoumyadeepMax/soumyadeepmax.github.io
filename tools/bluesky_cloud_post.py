"""Publish queued Bluesky video posts whose time has come (GitHub Actions; stdlib + gh).
bsqueue/<project>.json: {"project","due","asset","text","alt"} -> bsposted/<project>.json. Secrets never printed."""
import json, os, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bsky_core as bs
from assets import release_asset

now = datetime.now(timezone.utc)
Path("bsposted").mkdir(exist_ok=True)
due = [(json.loads(f.read_text(encoding="utf-8")), f) for f in sorted(Path("bsqueue").glob("*.json"))]
due = [(q, f) for q, f in due if datetime.fromisoformat(q["due"]) <= now]
if due:
    sess = bs.login(os.environ["BSKY_HANDLE"], os.environ["BSKY_APP_PASSWORD"])
for q, f in due:
    print(f"Posting {q['project']} (due {q['due']})", flush=True)
    try:
        with tempfile.TemporaryDirectory() as td:
            r = subprocess.run(["gh", "release", "download", "reels-queue", "-p", q["asset"], "-D", td, "--repo", os.environ["REPO"]])
            if r.returncode:
                raise RuntimeError("video file missing from release")
            blob = bs.upload_video(sess, Path(td, q["asset"]).read_bytes(), q["asset"])
        uri, link = bs.post_video(sess, blob, q["text"], q["alt"])
    except Exception as e:
        q["failures"] = q.get("failures", 0) + 1
        print(f"  failed ({q['failures']}): {e}", flush=True)
        if q["failures"] >= 3:
            Path("bsposted", f.name).write_text(json.dumps({"status": "failed", "error": str(e), "due": q["due"]}, indent=2))
            f.unlink(); release_asset(q["asset"])
        else:
            f.write_text(json.dumps(q, indent=2, ensure_ascii=False), encoding="utf-8")
        continue
    Path("bsposted", f.name).write_text(json.dumps({"status": "posted", "uri": uri, "permalink": link, "due": q["due"],
                                                    "posted": datetime.now(timezone.utc).isoformat()}, indent=2))
    f.unlink()
    release_asset(q["asset"])
    print(f"  posted: {link}", flush=True)
