"""Replace CatchThat Shorts that show the app's name with the fixed version (catchswap.json), 2-3 Jan 2027.
New video first, same title, description, thumbnail and release time; then the old one becomes private. Nothing is deleted.
A Short that is already public is replaced by a public one at once (owner's yes, 1 Jan), at most one per channel in each run.
A new upload counts as done when another video on the channel already has the title, so none goes up twice."""
import json, os, re, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
GO = "--go" in sys.argv; L = json.loads(Path("catchswap.json").read_text(encoding="utf-8")); CH = json.loads(Path("catchcomments.json").read_text(encoding="utf-8"))
for who in ("noodleton", "gamerrush", "fourth"):
    try:
        c = Credentials.from_authorized_user_info(json.loads(os.environ["YT_COMMENT_" + who.upper()])); c.refresh(Request())
        yt = build("youtube", "v3", credentials=c, cache_discovery=False); J = [x for x in L if x["who"] == who]
        up = yt.playlistItems().list(part="snippet", playlistId="UU" + CH[who]["channel"][2:], maxResults=50).execute()["items"]
        old = {x["id"]: x for x in yt.videos().list(part="snippet,status", id=",".join(j["old"] for j in J)).execute()["items"]}
        st = lambda j: old.get(j["old"], {}).get("status", {})
        live = [j for j in J if st(j).get("privacyStatus") == "public"]
        todo = sorted((j for j in J if st(j).get("publishAt") and j not in live), key=lambda j: st(j)["publishAt"])
        print(who, len(live), "public and", len(todo), "scheduled to swap", flush=True)
        fresh = 0   # public replacements uploaded in this run
        for j in live + todo:
            x = old[j["old"]]; s, at = x["snippet"], None if j in live else x["status"]["publishAt"]
            new = [u["snippet"]["resourceId"]["videoId"] for u in up if u["snippet"]["title"] == j["title"] and u["snippet"]["resourceId"]["videoId"] != j["old"]]
            if not new:
                if at is None and fresh: print(" ", j["k"], "public, next run"); continue
                if at and datetime.fromisoformat(at.replace("Z", "+00:00")) < datetime.now(timezone.utc) + timedelta(minutes=30): print(" ", j["k"], "too close to its release, left alone"); continue
                if not GO: print("  would swap", j["k"], at or "public"); fresh += at is None; continue
                # uploads can work while edits are out of allowance: change nothing on the old one first, so a failure stops before a duplicate goes up
                yt.videos().update(part="status", body={"id": j["old"], "status": {**({"privacyStatus": "private", "publishAt": at} if at else {"privacyStatus": "public"}), "selfDeclaredMadeForKids": False}}).execute()
                subprocess.run(["gh", "release", "download", "reels-queue", "-p", j["asset"], "--clobber"], check=True)
                b = {"snippet": {**{a: s[a] for a in ("description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if a in s}, "title": j["title"]},
                     "status": {**({"privacyStatus": "private", "publishAt": at} if at else {"privacyStatus": "public"}), "selfDeclaredMadeForKids": False}}
                new = [yt.videos().insert(part="snippet,status", body=b, media_body=MediaFileUpload(j["asset"], mimetype="video/mp4", resumable=True)).execute()["id"]]; fresh += at is None
            if GO:
                try: yt.thumbnails().set(videoId=new[0], media_body=MediaFileUpload(f"thumbs/catchthat-{j['k']}.jpg")).execute()
                except Exception as e: print("  no thumbnail", j["k"], str(e)[:120], flush=True)
                yt.videos().update(part="status", body={"id": j["old"], "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}).execute()
            print("  swapped", j["k"], j["old"], "->", new[0], at or "public", flush=True)
    except Exception as e: print(who, "stopped:", re.findall(r"'reason': '(\w+)'", str(e))[:1] or str(e)[:160], flush=True)
