"""One cloud poster for every platform (GitHub Actions). Runs up to BUDGET minutes:
  - uploads queued YouTube videos (ytqueue/) right away (YouTube itself publishes them at their slot),
  - and for Instagram (queue/), Threads (thqueue/) and Bluesky (bsqueue/) waits until each post's exact due time
    and posts it then. So the job only has to START sometime in the hour and a half before a slot; GitHub's
    schedule being late no longer makes a post late.
Results are committed after every step. Each platform's own script does the posting; secrets are never printed."""
import json, os, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

BUDGET = 100 * 60                 # stay well inside the job's 120-minute timeout
START = time.time()
POSTERS = [("queue", "tools/ig_cloud_post.py", "IG_TOKEN"), ("nqueue", "tools/ig_noodleton_post.py", "N_IG_TOKEN"), ("thqueue", "tools/threads_cloud_post.py", "THREADS_TOKEN"),
           ("bsqueue", "tools/bluesky_cloud_post.py", "BSKY_APP_PASSWORD"),
           ("pinqueue", "tools/pin_cloud_post.py", "PIN_TOKEN"), ("dmqueue", "tools/dm_cloud_post.py", "DM_SECRET")]
SAVE = ["queue", "posted", "nqueue", "nposted", "thqueue", "thposted", "bsqueue", "bsposted", "pinqueue", "pinposted", "dmqueue", "dmposted", "fbqueue", "fbposted", "ytqueue", "ytposted"]


def sh(*a, check=False):
    return subprocess.run(a, check=check)


def sync_in():
    sh("git", "pull", "-q", "--rebase")


def save(msg):
    sh("git", "add", "-A", *[d for d in SAVE if Path(d).exists()])
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode:
        sh("git", "commit", "-q", "-m", msg)
        for _ in range(5):
            if sh("git", "pull", "-q", "--rebase").returncode == 0 and sh("git", "push", "-q").returncode == 0:
                return
            time.sleep(10)


def due_times():
    out = []
    for d, _, _ in POSTERS:
        for f in Path(d).glob("*.json"):
            try:
                out.append(datetime.fromisoformat(json.loads(f.read_text(encoding="utf-8"))["due"]).timestamp())
            except Exception:
                pass
    return sorted(out)


last_yt = 0
last_fb = 0
while True:
    sync_in()
    if any(Path("ytqueue").glob("catchthat-*.json" if Path("PAUSE_YOUTUBE").exists() else "*.json")) and time.time() - last_yt > 45 * 60 and os.environ.get("YT_TOKEN"):
        print("== YouTube uploads", flush=True)
        sh(sys.executable, "tools/yt_cloud_upload.py"); last_yt = time.time()
        save("Upload queued YouTube Shorts")
    if any(Path("fbqueue").glob("*.json")) and time.time() - last_fb > 60 * 60 and os.environ.get("FB_PAGE_TOKEN"):
        print("== Facebook scheduling", flush=True)
        sh(sys.executable, "tools/fb_cloud_post.py"); last_fb = time.time()
        save("Schedule queued Facebook reels")
    now = time.time()
    if any(t <= now for t in due_times()):
        for d, script, secret in POSTERS:
            if os.environ.get(secret) and any(Path(d).glob("*.json")):
                print(f"== {script}", flush=True)
                sh(sys.executable, script)
        save("Post scheduled videos")
        continue
    upcoming = [t for t in due_times() if t > now]
    left = START + BUDGET - now
    if not upcoming or upcoming[0] - now > left:
        nxt = datetime.fromtimestamp(upcoming[0], timezone.utc).isoformat() if upcoming else "nothing queued"
        print(f"Next post: {nxt} — not within this run, stopping.", flush=True)
        break
    wait = upcoming[0] - now + 3
    print(f"Waiting {wait / 60:.1f} min for the post due {datetime.fromtimestamp(upcoming[0], timezone.utc).isoformat()}", flush=True)
    time.sleep(wait)
