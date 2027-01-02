"""Set the new-style thumbnails on Noodleton, GamerRush and the fourth channel, and the ones YouTube refused at upload on the fifth and
sixth (enthumbs.json lists what is left; their pictures are in <channel>thumbs/), at most CAP per channel
and allowance day (it starts 13:30 in India), so that link comments and replies always have room."""
import json, os, subprocess as sp, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
F = Path("enthumbs.json"); L = json.loads(F.read_text()); n = 0
CAP = {"noodleton": 24, "gamerrush": 24, "fourth": 10, "fifth": 12, "sixth": 12}; DAY = (datetime.now(timezone.utc) - timedelta(hours=8)).strftime("%Y-%m-%d"); U = L.setdefault("_used", {}).setdefault(DAY, {})
for who, V in L.items():
    if who.startswith("_") or not V: continue
    try:
        c = Credentials.from_authorized_user_info(json.loads(os.environ["YT_COMMENT_" + who.upper()])); c.refresh(Request()); y = build("youtube", "v3", credentials=c, cache_discovery=False)
        for v, k in list(V.items()):
            if U.get(who, 0) >= CAP.get(who, 10): print(who, "daily cap reached"); break
            y.thumbnails().set(videoId=v, media_body=MediaFileUpload(f"{who}thumbs/{k}.jpg" if Path(f"{who}thumbs/{k}.jpg").exists() else f"enthumbs/thumb-{k}.jpg", mimetype="image/jpeg")).execute(); del V[v]; n += 1; U[who] = U.get(who, 0) + 1; print(who, k, "set", flush=True)
    except Exception as e: print(who, type(e).__name__, str(e)[:160], flush=True)
print("left:", sum(len(v) for k, v in L.items() if not k.startswith("_")))
if n:
    F.write_text(json.dumps(L, indent=1) + "\n"); sp.run(["git", "config", "user.name", "plotpop-bot"]); sp.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"])
    sp.run(["git", "add", str(F)], check=True); sp.run(["git", "commit", "-q", "-m", "Thumbnails set"], check=True)
    for _ in range(5):
        if not sp.run(["git", "push", "-q"]).returncode: break
        sp.run(["git", "pull", "-q", "--rebase"])
