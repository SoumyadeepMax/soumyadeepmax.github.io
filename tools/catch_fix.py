"""Finish the CatchThat title and thumbnail changes of 1 Jan 2027 that hit the daily allowance (catchfix.json). Only changes what is still old."""
import io, json, os, sys, urllib.request
from pathlib import Path
from PIL import Image, ImageChops, ImageStat
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
GO = "--go" in sys.argv; bad = 0
L = json.loads(Path("catchfix.json").read_text(encoding="utf-8"))
pic = lambda f: Image.open(f).convert("RGB").resize((96, 54))
for who in ("gamerrush", "fourth"):
    c = Credentials.from_authorized_user_info(json.loads(os.environ["YT_COMMENT_" + who.upper()])); c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False); J = {x["id"]: x for x in L if x["who"] == who}
    try: items = yt.videos().list(part="snippet", id=",".join(J)).execute()["items"]
    except Exception as e: print(who, "not now:", str(e)[-90:]); bad += 1; continue
    for x in items:
        s, j = x["snippet"], J[x["id"]]
        try:
            if j.get("title") and s["title"] != j["title"]:
                b = {a: s[a] for a in ("description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if a in s}; b["title"] = j["title"]
                if GO: yt.videos().update(part="snippet", body={"id": x["id"], "snippet": b}).execute()
                print(who, x["id"], "title", "changed" if GO else "would change")
            if not j["k"].startswith("short"):
                f = f"thumbs/catchthat-{j['k']}.jpg"; old = pic(io.BytesIO(urllib.request.urlopen(s["thumbnails"]["medium"]["url"], timeout=20).read()))
                if sum(ImageStat.Stat(ImageChops.difference(old, pic(f))).mean) / 3 > 14:
                    if GO: yt.thumbnails().set(videoId=x["id"], media_body=MediaFileUpload(f, mimetype="image/jpeg")).execute()
                    print(who, x["id"], "thumbnail", "changed" if GO else "would change")
        except Exception as e: bad += 1; print(who, x["id"], "failed", str(e)[-90:])
print("problems:", bad)
