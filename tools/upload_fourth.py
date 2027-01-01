"""Upload the CatchThat videos that are still missing on the fourth channel (GitHub Actions, about hourly).
YouTube allows that channel about 10 uploads a day, so each run sends what it can and stops at the limit.
Nothing is stored: a video counts as done when its title is already among the channel's own uploads, so none goes up twice."""
import json, os, re, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

Q = json.loads(Path("fourthqueue.json").read_text(encoding="utf-8"))
now = lambda: datetime.now(timezone.utc)
if now() > datetime.fromisoformat(Q["stop"]): sys.exit(print("finished: past the last day"))
c = Credentials.from_authorized_user_info(json.loads(os.environ["YT_COMMENT_FOURTH"])); c.refresh(Request())
yt = build("youtube", "v3", credentials=c, cache_discovery=False)
try:
    me = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    assert me["id"] == Q["channel"], "wrong channel"
    up = yt.playlistItems().list(part="snippet", playlistId=me["contentDetails"]["relatedPlaylists"]["uploads"], maxResults=50).execute()["items"]
except HttpError as e:
    if "quota" in str(e).lower(): sys.exit(print("daily allowance used up, a later run continues"))
    raise
have = {x["snippet"]["title"] for x in up}
left = [v for v in Q["videos"] if v["title"] not in have and v.get("was") not in have]   # "was": the title before 1 Jan 22:30; those are replaced by catch_swap.py
print(len(Q["videos"]) - len(left), "already there,", len(left), "to upload", flush=True)
for v in left:
    subprocess.run(["gh", "release", "download", "reels-queue", "-p", v["asset"], "--clobber"], check=True)
    at = max(datetime.fromisoformat(v["at"]), now() + timedelta(minutes=20)).astimezone(timezone.utc)
    body = {"snippet": {"title": v["title"], "description": v["description"], "tags": Q["tags"], "categoryId": "20", "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},
            "status": {"privacyStatus": "private", "publishAt": at.strftime("%Y-%m-%dT%H:%M:%SZ"), "selfDeclaredMadeForKids": False}}
    if "--go" not in sys.argv: print("would upload", v["title"], at); continue
    try: vid = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(v["asset"], mimetype="video/mp4", resumable=True)).execute()["id"]
    except HttpError as e:
        why = re.findall(r'"reason": "(\w+)"', e.content.decode())[:1]; print("stopped:", why, flush=True)
        sys.exit(0 if why and why[0] in ("uploadLimitExceeded", "quotaExceeded") else 1)
    try: yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(v["thumb"], mimetype="image/jpeg")).execute(); t = "thumbnail set"
    except HttpError as e: t = f"thumbnail refused {e.resp.status}"
    print("uploaded", vid, v["title"], at.isoformat(), t, flush=True)
