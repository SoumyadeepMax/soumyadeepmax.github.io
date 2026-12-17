"""Publish queued Pinterest video pins whose time has come (GitHub Actions; stdlib + gh).
pinqueue/<project>.json: {"project","due","asset","title","description","link"} -> pinposted/<project>.json."""
import json, os, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pin_core as pc
from assets import release_asset

TOKEN, BOARD = os.environ["PIN_TOKEN"], os.environ["PIN_BOARD_ID"]
now = datetime.now(timezone.utc)
Path("pinposted").mkdir(exist_ok=True)
for f in sorted(Path("pinqueue").glob("*.json")):
    q = json.loads(f.read_text(encoding="utf-8"))
    if datetime.fromisoformat(q["due"]) > now:
        continue
    link = q.get("link")
    yp = Path("ytposted", f.name)
    if not link and yp.exists():
        vid = json.loads(yp.read_text()).get("id") or json.loads(yp.read_text()).get("video_id")
        link = f"https://youtube.com/shorts/{vid}" if vid else None
    print(f"Pinning {q['project']} (due {q['due']})", flush=True)
    try:
        with tempfile.TemporaryDirectory() as td:
            if subprocess.run(["gh", "release", "download", "reels-queue", "-p", q["asset"], "-D", td, "--repo", os.environ["REPO"]]).returncode:
                raise RuntimeError("video file missing from release")
            mid = pc.upload_video(TOKEN, Path(td, q["asset"]).read_bytes(), q["asset"])
        pid, url = pc.create_pin(TOKEN, BOARD, mid, q["title"], q["description"], link)
    except Exception as e:
        q["failures"] = q.get("failures", 0) + 1
        print(f"  failed ({q['failures']}): {e}", flush=True)
        if q["failures"] >= 3:
            Path("pinposted", f.name).write_text(json.dumps({"status": "failed", "error": str(e), "due": q["due"]}, indent=2))
            f.unlink(); release_asset(q["asset"])
        else:
            f.write_text(json.dumps(q, indent=2, ensure_ascii=False), encoding="utf-8")
        continue
    Path("pinposted", f.name).write_text(json.dumps({"status": "posted", "id": pid, "permalink": url, "due": q["due"],
                                                     "posted": datetime.now(timezone.utc).isoformat()}, indent=2))
    f.unlink(); release_asset(q["asset"])
    print(f"  posted: {url}", flush=True)
