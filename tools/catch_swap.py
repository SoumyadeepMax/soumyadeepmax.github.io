"""Replace CatchThat videos that show or say the app's name with the fixed version (catchswap.json). Owner's wish, 1 Jan 2027: same format for Shorts and long videos.
New video first (new title, cleaned description, thumbnail, same release time), then the old one becomes private. Nothing is deleted.
Order per channel: one public Short, then scheduled videos by release time, then one public long video. A video counts as done when another one on the channel
has the new title, so none goes up twice. Every step that changes something stops at the first refusal; a later run continues."""
import json, os, re, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from catch_text import clean
GO = "--go" in sys.argv; CAP = 16   # new uploads per channel and allowance day, so that link comments and replies always have room
L = json.loads(Path("catchswap.json").read_text(encoding="utf-8")); CH = json.loads(Path("catchcomments.json").read_text(encoding="utf-8")); CH["plotpop"]["channel"] = CH["plotpop"].get("channel") or "UCboSDCOTc9hdqTETN9szHfw"
Q4 = [{v["title"], v.get("was")} for v in json.loads(Path("fourthqueue.json").read_text(encoding="utf-8"))["videos"]]
now = datetime.now(timezone.utc); day = now.replace(hour=8, minute=0, second=0, microsecond=0); day -= timedelta(days=now < day)   # the allowance refills at 08:00 UTC
when = lambda t: datetime.fromisoformat(t.replace("Z", "+00:00"))
for who in [w for w in ("plotpop", "noodleton", "gamerrush", "fourth") if os.environ.get("YT_COMMENT_" + w.upper())]:
    try:
        c = Credentials.from_authorized_user_info(json.loads(os.environ["YT_COMMENT_" + who.upper()])); c.refresh(Request())
        yt = build("youtube", "v3", credentials=c, cache_discovery=False); J = [x for x in L if x["who"] == who]
        up, page = [], None
        for _ in range(3):
            r = yt.playlistItems().list(part="snippet", playlistId="UU" + CH[who]["channel"][2:], maxResults=50, pageToken=page).execute(); up += r["items"]; page = r.get("nextPageToken")
            if not page: break
        old = {x["id"]: x for x in yt.videos().list(part="snippet,status", id=",".join(j["old"] for j in J)).execute()["items"]}
        have = {u["snippet"]["title"] for u in up}
        for j in J:   # stopped by hand in Studio: the new version takes the slot in "held"
            s = old.get(j["old"], {}).get("status", {})
            if j.get("held") and s.get("privacyStatus") == "private" and not s.get("publishAt") and not any(u["snippet"]["title"] == j["title"] and u["snippet"]["resourceId"]["videoId"] != j["old"] for u in up): s["publishAt"] = j["held"]
        st = lambda j: old.get(j["old"], {}).get("status", {})
        live = [j for j in J if st(j).get("privacyStatus") == "public"]
        todo = sorted((j for j in J if st(j).get("publishAt") and j not in live), key=lambda j: st(j)["publishAt"])
        short = [j for j in live if j["k"].startswith("short")]; long = [j for j in live if j not in short]
        if who == "fourth" and any(not q & have for q in Q4): todo, long = [], []   # this channel takes about 10 uploads a day: the videos it does not have yet come first
        used = sum(when(u["snippet"]["publishedAt"]) > day for u in up)
        print(who, len(short), "public Shorts,", len(todo), "scheduled,", len(long), "public long videos to swap;", used, "uploads today", flush=True)
        fresh = set(); tested = False
        for j in short + todo + long:
            x = old[j["old"]]; s = x["snippet"]; pub = j in live; at = None if pub else st(j)["publishAt"]; kind = j["k"].startswith("short")
            new = [u["snippet"]["resourceId"]["videoId"] for u in up if u["snippet"]["title"] == j["title"] and u["snippet"]["resourceId"]["videoId"] != j["old"]]
            if not new:
                if pub and kind in fresh: print(" ", j["k"], "public, next run"); continue
                if at and when(at) < datetime.now(timezone.utc) + timedelta(minutes=30): print(" ", j["k"], "too close to its release, left alone"); continue
                if used >= CAP and who != "plotpop": print("  daily cap reached"); break
                if pub: fresh.add(kind)
                if not GO: print("  would swap", j["k"], at or "public"); continue
                state = {**({"privacyStatus": "private", "publishAt": at} if at else {"privacyStatus": "public"}), "selfDeclaredMadeForKids": False}
                subprocess.run(["gh", "release", "download", "reels-queue", "-p", j["asset"], "--clobber"], check=True)
                # uploads can work while edits are out of allowance: try an edit that changes nothing first, so no duplicate goes up
                if not tested: yt.videos().update(part="status", body={"id": j["old"], "status": state}).execute(); tested = True
                b = {"snippet": {**{a: s[a] for a in ("categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if a in s}, "title": j["title"], "description": clean(s["description"])}, "status": state}
                new = [yt.videos().insert(part="snippet,status", body=b, media_body=MediaFileUpload(j["asset"], mimetype="video/mp4", resumable=True)).execute()["id"]]; used += 1
            if GO:
                try: yt.thumbnails().set(videoId=new[0], media_body=MediaFileUpload(f"thumbs/catchthat-{j['k']}.jpg")).execute()
                except Exception as e: print("  no thumbnail", j["k"], str(e)[:120], flush=True)
                yt.videos().update(part="status", body={"id": j["old"], "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}).execute()
            print("  swapped" if GO else "  would hide old", j["k"], j["old"], "->", new[0], at or "public", flush=True)
    except Exception as e: print(who, "stopped:", re.findall(r"'reason': '(\w+)'", str(e))[:1] or str(e)[:160], flush=True)
