"""Set the English videos' thumbnails on Noodleton and GamerRush once the daily allowance is back (enthumbs.json lists what is left)."""
import json, os, subprocess as sp, urllib.request
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
F = Path("enthumbs.json"); L = json.loads(F.read_text()); n = 0
for who, V in L.items():
    try:
        c = Credentials.from_authorized_user_info(json.loads(os.environ["YT_COMMENT_" + who.upper()])); c.refresh(Request()); y = build("youtube", "v3", credentials=c, cache_discovery=False)
        for v, k in list(V.items()):
            y.thumbnails().set(videoId=v, media_body=MediaFileUpload(f"enthumbs/thumb-{k}.jpg", mimetype="image/jpeg")).execute(); del V[v]; n += 1; print(who, k, "set", flush=True)
    except Exception as e: print(who, type(e).__name__, str(e)[:160], flush=True)
print("left:", sum(map(len, L.values())))
if n:
    F.write_text(json.dumps(L, indent=1) + "\n"); sp.run(["git", "config", "user.name", "plotpop-bot"]); sp.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"])
    sp.run(["git", "add", str(F)], check=True); sp.run(["git", "commit", "-q", "-m", "English thumbnails set"], check=True)
    for _ in range(5):
        if not sp.run(["git", "push", "-q"]).returncode: break
        sp.run(["git", "pull", "-q", "--rebase"])
