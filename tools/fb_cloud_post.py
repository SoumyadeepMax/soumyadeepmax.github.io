"""Schedule queued Facebook Page Reels once their slot is inside Facebook's scheduling window (GitHub Actions; stdlib + gh).
fbqueue/<project>.json: {"project","due","asset","description"}. When due - now <= WINDOW, the reel is uploaded and
scheduled natively on the Page (Facebook then publishes it at `due` by itself) -> fbposted/<project>.json.
Posts whose slot has already passed are published right away. Secrets (FB_PAGE_TOKEN, FB_PAGE_ID) are never printed."""
import json, os, re, subprocess, tempfile, time, urllib.error, urllib.parse, urllib.request, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from assets import release_asset

API = "https://graph.facebook.com/v23.0"
TOKEN, PAGE = os.environ["FB_PAGE_TOKEN"], os.environ["FB_PAGE_ID"]
WINDOW = timedelta(days=24)          # Facebook allows ~29 days; stay well inside
LEAD = timedelta(minutes=20)         # closer than this to the slot: publish now instead of scheduling


def call(method, url, params=None, data=None, headers=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {re.sub(r'EAA[A-Za-z0-9]+', '***', e.read().decode('utf-8', 'replace'))[:400]}")


def post(q, path):
    vid = call("POST", f"{API}/{PAGE}/video_reels", {"upload_phase": "start", "access_token": TOKEN}, data=b"")["video_id"]
    data = path.read_bytes()
    r = call("POST", f"https://rupload.facebook.com/video-upload/v23.0/{vid}", data=data,
             headers={"Authorization": "OAuth " + TOKEN, "offset": "0", "file_size": str(len(data)),
                      "Content-Type": "application/octet-stream"})
    if not r.get("success"):
        raise RuntimeError(f"upload not accepted: {r}")
    due = datetime.fromisoformat(q["due"])
    fin = {"upload_phase": "finish", "video_id": vid, "description": q["description"], "access_token": TOKEN}
    if due - datetime.now(timezone.utc) > LEAD:
        fin.update(video_state="SCHEDULED", scheduled_publish_time=str(int(due.timestamp())))
    else:
        fin["video_state"] = "PUBLISHED"
    call("POST", f"{API}/{PAGE}/video_reels", fin, data=b"")
    return vid, fin["video_state"]


now = datetime.now(timezone.utc)
Path("fbposted").mkdir(exist_ok=True)
for f in sorted(Path("fbqueue").glob("*.json")):
    q = json.loads(f.read_text(encoding="utf-8"))
    if datetime.fromisoformat(q["due"]) - now > WINDOW:
        continue
    print(f"Facebook: {q['project']} (slot {q['due']})", flush=True)
    try:
        with tempfile.TemporaryDirectory() as td:
            if subprocess.run(["gh", "release", "download", "reels-queue", "-p", q["asset"], "-D", td, "--repo", os.environ["REPO"]]).returncode:
                raise RuntimeError("video file missing from release")
            vid, state = post(q, Path(td, q["asset"]))
    except Exception as e:
        q["failures"] = q.get("failures", 0) + 1
        print(f"  failed ({q['failures']}): {e}", flush=True)
        if q["failures"] >= 3:
            Path("fbposted", f.name).write_text(json.dumps({"status": "failed", "error": str(e), "due": q["due"]}, indent=2))
            f.unlink(); release_asset(q["asset"])
        else:
            f.write_text(json.dumps(q, indent=2, ensure_ascii=False), encoding="utf-8")
        continue
    link = f"https://www.facebook.com/reel/{vid}"
    Path("fbposted", f.name).write_text(json.dumps({"status": state.lower(), "video_id": vid, "permalink": link,
                                                    "due": q["due"], "at": datetime.now(timezone.utc).isoformat()}, indent=2))
    f.unlink(); release_asset(q["asset"])
    print(f"  {state.lower()}: {link}", flush=True)
