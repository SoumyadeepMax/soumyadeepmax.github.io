"""Upload queued PlotPop Shorts to YouTube (GitHub Actions). ytqueue/<project>.json:
{"project","publish_at" (ISO with offset),"asset","title","description","tags"}.
Uploads in publish_at order until the daily API quota runs out; scheduled with publishAt (private until then).
If the slot is under 15 min away or passed, uploads public right away. Result -> ytposted/<project>.json.
Credentials: YT_TOKEN secret (authorized-user JSON with refresh token); never printed."""
import json, os, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

sys.path.insert(0, str(Path(__file__).parent))
from assets import release_asset

BACKOFF = Path("ytposted", "_backoff.txt")   # after YouTube refuses, wait 3 h before trying again
if BACKOFF.exists() and float(BACKOFF.read_text() or 0) > datetime.now(timezone.utc).timestamp():
    print("YouTube refused uploads recently; next try after",
          datetime.fromtimestamp(float(BACKOFF.read_text()), timezone.utc).isoformat(timespec="minutes"), flush=True)
    sys.exit(0)
creds = Credentials.from_authorized_user_info(json.loads(os.environ["YT_TOKEN"]))
creds.refresh(Request())
yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
now = datetime.now(timezone.utc)
Path("ytposted").mkdir(exist_ok=True)
items = sorted(((json.loads(f.read_text(encoding="utf-8")), f) for f in Path("ytqueue").glob("catchthat-*.json" if Path("PAUSE_YOUTUBE").exists() else "*.json")),
               key=lambda x: x[0]["publish_at"])
for q, f in items:
    when = datetime.fromisoformat(q["publish_at"])
    late = when < now + timedelta(minutes=15)
    status = {"privacyStatus": "public" if late else "private", "selfDeclaredMadeForKids": False, "embeddable": True}
    if not late:
        status["publishAt"] = when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = {"snippet": {"title": q["title"], "description": q["description"], "tags": q.get("tags", []),
                        "categoryId": q.get("category", "23"), "defaultLanguage": "en", "defaultAudioLanguage": q.get("audio", "en")}, "status": status}
    with tempfile.TemporaryDirectory() as td:
        r = subprocess.run(["gh", "release", "download", "reels-queue", "-p", q["asset"], "-D", td, "--repo", os.environ["REPO"]])
        if r.returncode:
            print(f"{q['project']}: video file missing from release; skipping", flush=True); continue
        print(f"Uploading {q['project']} for {q['publish_at']}{' (late: public now)' if late else ''}", flush=True)
        req = yt.videos().insert(part="snippet,status", body=body,
                                 media_body=MediaFileUpload(str(Path(td, q["asset"])), mimetype="video/mp4",
                                                            chunksize=8 * 1024 * 1024, resumable=True))
        try:
            resp = None
            while resp is None:
                _, resp = req.next_chunk()
        except HttpError as e:
            msg = e.content.decode(errors="ignore")
            if "quotaExceeded" in msg or "uploadLimitExceeded" in msg:
                Path("ytposted").mkdir(exist_ok=True)
                if "quotaExceeded" in msg:   # API quota resets at midnight US Pacific (08:00 UTC; 07:00 in US summer)
                    from zoneinfo import ZoneInfo
                    la = datetime.now(ZoneInfo("America/Los_Angeles"))
                    nxt = (la + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
                    BACKOFF.write_text(str(nxt.timestamp()))
                    print(f"Daily YouTube API quota used up (quotaExceeded); next try after it resets at {nxt.astimezone(timezone.utc).isoformat(timespec='minutes')}.", flush=True); break
                BACKOFF.write_text(str((datetime.now(timezone.utc) + timedelta(hours=3)).timestamp()))
                print("YouTube channel upload limit reached (uploadLimitExceeded); trying again in 3 hours.", flush=True); break
            import re as _re
            why = "; ".join(sorted(set(_re.findall(r'"reason":\s*"([^"]+)"', msg)))) or msg[:200].replace("\n", " ")
            print(f"  failed: HTTP {e.resp.status} ({why})", flush=True)
            if e.resp.status in (403, 429):
                Path("ytposted").mkdir(exist_ok=True)
                BACKOFF.write_text(str((datetime.now(timezone.utc) + timedelta(hours=3)).timestamp()))
                print("YouTube is refusing uploads right now; trying again in 3 hours.", flush=True); break
            continue
    url = f"https://youtube.com/shorts/{resp['id']}"
    if q.get("thumb"):   # optional picture, a path in this repo; a failure never stops the queue
        try:
            yt.thumbnails().set(videoId=resp["id"], media_body=MediaFileUpload(q["thumb"], mimetype="image/jpeg")).execute()
        except Exception as e:
            print(f"  thumbnail not set: {type(e).__name__}", flush=True)
    Path("ytposted", f.name).write_text(json.dumps({"status": "uploaded", "id": resp["id"], "url": url, "title": q["title"],
        "publishAt": None if late else q["publish_at"], "privacy": status["privacyStatus"],
        "uploaded": datetime.now(timezone.utc).isoformat(timespec="seconds")}, indent=2))
    f.unlink()
    release_asset(q["asset"])
    print(f"  done: {url}", flush=True)
