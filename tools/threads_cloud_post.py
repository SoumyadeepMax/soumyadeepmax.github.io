"""Publish queued Threads video posts whose time has come (GitHub Actions; stdlib only).
thqueue/<project>.json: {"project","due","asset","video_url","text"} -> thposted/<project>.json. Token never printed."""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from assets import release_asset

API = "https://graph.threads.net/v1.0"
TOKEN, USER = os.environ["THREADS_TOKEN"], os.environ["THREADS_USER_ID"]


def call(method, url, params):
    url += "?" + urllib.parse.urlencode({**params, "access_token": TOKEN})
    req = urllib.request.Request(url, data=b"" if method == "POST" else None, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace').replace(TOKEN, '***')[:400]}")


def post(q):
    c = call("POST", f"{API}/{USER}/threads", {"media_type": "VIDEO", "video_url": q["video_url"], "text": q["text"],
                                               "topic_tag": "PlotTwist"})
    for _ in range(90):
        st = call("GET", f"{API}/{c['id']}", {"fields": "status,error_message"})
        if st.get("status") == "FINISHED":
            break
        if st.get("status") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"processing failed: {st.get('error_message')}")
        time.sleep(10)
    else:
        raise RuntimeError("processing timed out")
    pub = call("POST", f"{API}/{USER}/threads_publish", {"creation_id": c["id"]})
    return pub["id"], call("GET", f"{API}/{pub['id']}", {"fields": "permalink"}).get("permalink")


now = datetime.now(timezone.utc)
Path("thposted").mkdir(exist_ok=True)
for f in sorted(Path("thqueue").glob("*.json")):
    q = json.loads(f.read_text(encoding="utf-8"))
    if datetime.fromisoformat(q["due"]) > now:
        continue
    print(f"Posting {q['project']} (due {q['due']})", flush=True)
    try:
        mid, link = post(q)
    except Exception as e:
        q["failures"] = q.get("failures", 0) + 1
        print(f"  failed ({q['failures']}): {e}", flush=True)
        if q["failures"] >= 3:
            Path("thposted", f.name).write_text(json.dumps({"status": "failed", "error": str(e), "due": q["due"]}, indent=2))
            f.unlink(); release_asset(q["asset"])
        else:
            f.write_text(json.dumps(q, indent=2, ensure_ascii=False), encoding="utf-8")
        continue
    Path("thposted", f.name).write_text(json.dumps({"status": "posted", "id": mid, "permalink": link, "due": q["due"],
                                                    "posted": datetime.now(timezone.utc).isoformat()}, indent=2))
    f.unlink()
    release_asset(q["asset"])
    print(f"  posted: {link}", flush=True)
