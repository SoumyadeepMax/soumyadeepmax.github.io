"""Publish queued Instagram Reels whose time has come (runs in GitHub Actions; stdlib only).
queue/<project>.json: {"project","due" (ISO with offset),"video_url","asset","caption","share_to_feed"}
On success: writes posted/<project>.json {status: posted, id, permalink, posted}, deletes the queue file and the release asset.
On failure: keeps the queue file and retries next run; after 3 failures writes posted/<project>.json {status: failed, error}.
The token is read from the IG_TOKEN secret and never printed."""
import json, os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from assets import release_asset

API = "https://graph.facebook.com/v23.0"
TOKEN, USER = os.environ["IG_TOKEN"], os.environ["IG_USER_ID"]
QD, PD = os.environ.get("IG_QUEUE", "queue"), os.environ.get("IG_POSTED", "posted")   # a second account uses its own folders (tools/ig_noodleton_post.py)


def call(method, url, params):
    url += "?" + urllib.parse.urlencode({**params, "access_token": TOKEN})
    req = urllib.request.Request(url, data=b"" if method == "POST" else None, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {re.sub(r'EAA[A-Za-z0-9]+', '***', e.read().decode('utf-8', 'replace'))[:400]}")


def post(q):
    c = call("POST", f"{API}/{USER}/media", {"media_type": "REELS", "video_url": q["video_url"], "caption": q["caption"],
                                            "share_to_feed": "true" if q.get("share_to_feed") else "false"})
    for _ in range(100):
        st = call("GET", f"{API}/{c['id']}", {"fields": "status_code,status"})
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"processing failed: {st.get('status')}")
        time.sleep(10)
    else:
        raise RuntimeError("processing timed out")
    pub = call("POST", f"{API}/{USER}/media_publish", {"creation_id": c["id"]})
    return pub["id"], call("GET", f"{API}/{pub['id']}", {"fields": "permalink"}).get("permalink")


now = datetime.now(timezone.utc)
Path(PD).mkdir(exist_ok=True)
for f in sorted(Path(QD).glob("*.json"), key=lambda f: json.loads(f.read_text(encoding="utf-8"))["due"]):
    q = json.loads(f.read_text(encoding="utf-8"))
    if datetime.fromisoformat(q["due"]) > now:
        continue
    print(f"Posting {q['project']} (due {q['due']})", flush=True)
    try:
        mid, link = post(q)
    except Exception as e:
        q["failures"] = q.get("failures", 0) + 1
        q["last_error"] = str(e)
        print(f"  failed ({q['failures']}): {e}", flush=True)
        if q["failures"] >= 3:
            Path(PD, f.name).write_text(json.dumps({"status": "failed", "error": str(e), "due": q["due"]}, indent=2))
            f.unlink()
        else:
            f.write_text(json.dumps(q, indent=2, ensure_ascii=False), encoding="utf-8")
        continue
    Path(PD, f.name).write_text(json.dumps({"status": "posted", "id": mid, "permalink": link, "due": q["due"],
                                                  "posted": datetime.now(timezone.utc).isoformat()}, indent=2))
    f.unlink()
    if q.get("comment"):   # first comment (CatchThat Shorts: where the link is); a failure never affects the post
        try: call("POST", f"{API}/{mid}/comments", {"message": q["comment"]}); print("  comment added", flush=True)
        except Exception as e: print("  comment failed:", e, flush=True)
    release_asset(q["asset"])  # kept if the YouTube queue still needs the same file
    print(f"  posted: {link}", flush=True)
