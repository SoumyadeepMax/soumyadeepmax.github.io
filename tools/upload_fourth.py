"""Upload the CatchThat videos that are still missing on the fourth channel, or with the argument "fifth" or "sixth" on that channel
(Frost Slayer, fifthqueue.json; ShortPop, sixthqueue.json), or "noodleton" / "gamerrush" (the no-name versions that go up as extra
videos since the swap job was stopped on 2 Jan 2027; catchlater.yml). GitHub Actions, about hourly. YouTube allows a channel only so many uploads a day (about 10 on
the fourth, about 7 on the fifth), so each run sends what it can and stops at the limit.
A video counts as done when its title is already among the channel's own uploads, so none goes up twice. The only thing stored is the
time YouTube last refused an upload (uploadlimit.json): the limit is a rolling 24 hours, so until the oldest upload of that day is 24 hours
old a run does not try again. A refused try still costs daily allowance and a download, and the comment jobs need that allowance."""
import atexit, json, os, re, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

WHO = next((a for a in sys.argv[1:] if not a.startswith("-")), "fourth")
Q = json.loads(Path(WHO + "queue.json").read_text(encoding="utf-8"))
now = lambda: datetime.now(timezone.utc)
if now() > datetime.fromisoformat(Q["stop"]): sys.exit(print("finished: past the last day"))
REST = (json.loads(Path("allowance.json").read_text()) if Path("allowance.json").exists() else {}).get(WHO)   # see allowance.json: no call to Google before this time
if REST and now() < datetime.fromisoformat(REST) and "--force" not in sys.argv: sys.exit(print("resting until", REST, "- this channel's Google allowance is nearly used up and the link comments come first"))
c = Credentials.from_authorized_user_info(json.loads(os.environ["YT_COMMENT_" + WHO.upper()])); c.refresh(Request())
yt = build("youtube", "v3", credentials=c, cache_discovery=False)
if os.environ.get("GITHUB_ACTIONS") and WHO != "fourth": time.sleep(75)   # a run that starts right after another must find that run's last upload in the list
try:
    me = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    assert me["id"] == Q["channel"], "wrong channel"
    up, page = [], None
    while len(up) < 200:
        r = yt.playlistItems().list(part="snippet", playlistId=me["contentDetails"]["relatedPlaylists"]["uploads"], maxResults=50, pageToken=page).execute()
        up += r["items"]; page = r.get("nextPageToken")
        if not page: break
except HttpError as e:
    if "quota" in str(e).lower(): sys.exit(print("daily allowance used up, a later run continues"))
    raise
have = {}   # title -> the channel's videos that carry it
for x in up: have.setdefault(x["snippet"]["title"], set()).add(x["snippet"]["resourceId"]["videoId"])
LIM, hit = Path("uploadlimit.json"), None   # hit: set when YouTube refuses an upload in this run
ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
told = (json.loads(LIM.read_text()) if LIM.exists() else {}).get(WHO)
if told and "--force" not in sys.argv:
    t0, times = ts(told), sorted(ts(x["snippet"]["publishedAt"]) for x in up)
    if not any(t > t0 for t in times):   # nothing has gone up since YouTube said no
        day = [t for t in times if t0 - timedelta(hours=24) < t]
        free = min(day[0] + timedelta(hours=24, minutes=3), t0 + timedelta(hours=24)) if day else t0 + timedelta(hours=3)
        if now() < free: sys.exit(print("YouTube's daily upload limit was reached at", t0.strftime("%d %b %H:%M UTC") + ";", "the next try is after", free.strftime("%d %b %H:%M UTC")))
miss = {}   # thumbnails YouTube refused (a channel without phone verification, or too many at once): listed in enthumbs.json, the thumbnail job sets them later

def save():
    if not (miss or hit) or not os.environ.get("GITHUB_ACTIONS"): return
    run = lambda *a: subprocess.run(a).returncode
    run("git", "config", "user.name", "plotpop-bot"); run("git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    for _ in range(5):
        run("git", "pull", "-q", "--rebase")
        if miss: F = Path("enthumbs.json"); L = json.loads(F.read_text()); L.setdefault(WHO, {}).update(miss); F.write_text(json.dumps(L, indent=1) + "\n")
        if hit: L = json.loads(LIM.read_text()) if LIM.exists() else {}; L[WHO] = hit; LIM.write_text(json.dumps(L, indent=1) + "\n")
        run("git", "add", "enthumbs.json", "uploadlimit.json"); run("git", "commit", "-q", "-m", "Upload limit reached" if hit else "Thumbnails still to set")
        if not run("git", "push", "-q"): return
atexit.register(save)
IST, last = timezone(timedelta(hours=5, minutes=30)), None

def when(v):
    """The video's own time; if that has passed (the upload limit held it back), the next odd hour in India, where the link-comment job
    is waiting anyway, and never the same hour as the late video before it."""
    global last
    at, late = datetime.fromisoformat(v["at"]), now() + timedelta(minutes=20)
    if at < late or (last and at <= last):
        at = late.astimezone(IST).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        if at.hour % 2 == 0: at += timedelta(hours=1)
        if last and at <= last: at = last + timedelta(hours=2)
    last = at
    return at.astimezone(timezone.utc)

# "was": the title before 1 Jan 22:30 (the old version stands for this entry). "old": an earlier version that stays on the channel;
# it does not count as this video even when both carry the same title. "after": not uploaded before this time.
there = lambda v: bool(have.get(v["title"], set()) - {v.get("old")}) or v.get("was") in have
left = [v for v in Q["videos"] if not there(v)]
print(len(Q["videos"]) - len(left), "already there,", len(left), "to upload", flush=True)
for v in left:
    if v.get("after") and now() < datetime.fromisoformat(v["after"]): print("not yet:", v["title"], "waits until", v["after"], flush=True); continue
    at = when(v)
    body = {"snippet": {"title": v["title"], "description": v["description"], "tags": v.get("tags", Q["tags"]), "categoryId": "20", "defaultLanguage": v.get("lang", "hi"), "defaultAudioLanguage": v.get("lang", "hi")},
            "status": {"privacyStatus": "private", "publishAt": at.strftime("%Y-%m-%dT%H:%M:%SZ"), "selfDeclaredMadeForKids": False}}
    if "--go" not in sys.argv: print("would upload", v["title"], at); continue
    if subprocess.run(["gh", "release", "download", v.get("release", "reels-queue"), "-p", v["asset"], "--clobber"]).returncode: print("not hosted yet, skipped:", v["asset"], flush=True); continue
    try: vid = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(v["asset"], mimetype="video/mp4", resumable=True)).execute()["id"]
    except HttpError as e:
        why = re.findall(r'"reason": "(\w+)"', e.content.decode())[:1]; print("stopped:", why, flush=True)
        if why == ["uploadLimitExceeded"]: hit = now().strftime("%Y-%m-%dT%H:%M:%SZ")
        sys.exit(0 if why and why[0] in ("uploadLimitExceeded", "quotaExceeded") else 1)
    try: yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(v["thumb"], mimetype="image/jpeg")).execute(); t = "thumbnail set"
    except HttpError as e: t = f"thumbnail refused {e.resp.status}"; miss[vid] = v["k"]
    print("uploaded", vid, v["title"], at.isoformat(), t, flush=True); Path(v["asset"]).unlink(missing_ok=True)
