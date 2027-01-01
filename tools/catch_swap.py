"""Replace scheduled CatchThat Shorts that show the app's name with the fixed version (catchswap.json), 2-3 Jan 2027.
New video first, same title, description and release time; then the old one loses its release time and stays private. Nothing is deleted.
A new upload counts as done when another video on the channel already has the title, so none goes up twice."""
import json, os, re, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
GO = "--go" in sys.argv; L = json.loads(Path("catchswap.json").read_text(encoding="utf-8")); CH = json.loads(Path("catchcomments.json").read_text(encoding="utf-8"))
for who in ("noodleton", "gamerrush"):
    try:
        c = Credentials.from_authorized_user_info(json.loads(os.environ["YT_COMMENT_" + who.upper()])); c.refresh(Request())
        yt = build("youtube", "v3", credentials=c, cache_discovery=False); J = [x for x in L if x["who"] == who]
        up = yt.playlistItems().list(part="snippet", playlistId="UU" + CH[who]["channel"][2:], maxResults=50).execute()["items"]
        old = {x["id"]: x for x in yt.videos().list(part="snippet,status", id=",".join(j["old"] for j in J)).execute()["items"]}
        todo = sorted((j for j in J if old.get(j["old"], {}).get("status", {}).get("publishAt")), key=lambda j: old[j["old"]]["status"]["publishAt"])
        print(who, len(todo), "to swap", flush=True)
        for j in todo:
            x = old[j["old"]]; s, at = x["snippet"], x["status"]["publishAt"]
            new = [u["snippet"]["resourceId"]["videoId"] for u in up if u["snippet"]["title"] == j["title"] and u["snippet"]["resourceId"]["videoId"] != j["old"]]
            if not new:
                if datetime.fromisoformat(at.replace("Z", "+00:00")) < datetime.now(timezone.utc) + timedelta(minutes=30): print(" ", j["k"], "too close to its release, left alone"); continue
                if not GO: print("  would swap", j["k"], at); continue
                subprocess.run(["gh", "release", "download", "reels-queue", "-p", j["asset"], "--clobber"], check=True)
                b = {"snippet": {**{a: s[a] for a in ("description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if a in s}, "title": j["title"]},
                     "status": {"privacyStatus": "private", "publishAt": at, "selfDeclaredMadeForKids": False}}
                new = [yt.videos().insert(part="snippet,status", body=b, media_body=MediaFileUpload(j["asset"], mimetype="video/mp4", resumable=True)).execute()["id"]]
            if GO: yt.videos().update(part="status", body={"id": j["old"], "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}).execute()
            print("  swapped", j["k"], j["old"], "->", new[0], at, flush=True)
    except Exception as e: print(who, "stopped:", re.findall(r"'reason': '(\w+)'", str(e))[:1] or str(e)[:160], flush=True)
