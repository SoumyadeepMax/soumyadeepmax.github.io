"""Post the owner's CatchThat link comment on each CatchThat video the moment it is public (GitHub Actions).
If a release time (every 4 hours, see catchcomments.json "slots") is less than WAIT minutes away, this run waits for it, then
looks every 15 seconds until the new videos are public and comments at once. Started about hourly by the Autopost timer.
Never comments twice: a video that already has a comment with the link from its own channel is skipped.
Video lists: ytposted/catchthat-*.json (PlotPop) and catchcomments.json. Pinning is not possible here (YouTube's API has no pin)."""
import json, os, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

CODE = "catchthat.live/i/C0oOeC29"
GO, WAIT = "--go" in sys.argv, 100
load = lambda: json.loads(Path("catchcomments.json").read_text(encoding="utf-8"))
CFG = load()
now = lambda: datetime.now(timezone.utc)

def next_slot(t):
    a, b = (datetime.fromisoformat(x) for x in (CFG["slots"]["first"], CFG["slots"]["last"]))
    s = a
    while s <= b and s < t: s += timedelta(hours=CFG["slots"]["hours"])
    return s if s <= b else None

YT = {}
for who, env in (("plotpop", "YT_COMMENT_PLOTPOP"), ("noodleton", "YT_COMMENT_NOODLETON"), ("gamerrush", "YT_COMMENT_GAMERRUSH"), ("fourth", "YT_COMMENT_FOURTH")):
    if not os.environ.get(env): print(who, "no sign-in"); continue
    try:
        c = Credentials.from_authorized_user_info(json.loads(os.environ[env])); c.refresh(Request())
        y = build("youtube", "v3", credentials=c, cache_discovery=False)
        assert y.channels().list(part="id", mine=True).execute()["items"][0]["id"] == CFG[who]["channel"], "wrong channel"
        YT[who] = y
    except Exception as e: print(who, "skipped this run:", type(e).__name__, str(e)[-160:], flush=True)   # one channel's trouble must not stop the others

hard = []   # real failures; a used-up daily allowance is normal and clears by itself at 13:30 in India
out = lambda e: "quota" in str(e).lower()
done = {w: set() for w in YT}   # videos known to have the comment

def videos(who):
    V = dict(CFG[who]["videos"])
    if who == "plotpop":
        for f in Path("ytposted").glob("catchthat-*.json"):
            V.setdefault(json.loads(f.read_text(encoding="utf-8"))["id"], f.stem.removeprefix("catchthat-"))
    if who == "fourth":   # uploaded online a few at a time: find them by title among the channel's own uploads
        T = {v["title"]: v["k"] for v in json.loads(Path("fourthqueue.json").read_text(encoding="utf-8"))["videos"]}
        for x in YT[who].playlistItems().list(part="snippet", playlistId="UU" + CFG[who]["channel"][2:], maxResults=50).execute()["items"]:
            if x["snippet"]["title"] in T: V.setdefault(x["snippet"]["resourceId"]["videoId"], T[x["snippet"]["title"]])
    W = {x["title"]: x["k"] for x in json.loads(Path("catchswap.json").read_text(encoding="utf-8")) if x["who"] == who} if Path("catchswap.json").exists() else {}
    if W:   # Shorts replaced on 2 Jan: the new videos carry the same titles
        for x in YT[who].playlistItems().list(part="snippet", playlistId="UU" + CFG[who]["channel"][2:], maxResults=50).execute()["items"]:
            if x["snippet"]["title"] in W: V.setdefault(x["snippet"]["resourceId"]["videoId"], W[x["snippet"]["title"]])
    return V

def sweep(who):
    """Comment on every public video that lacks the link; returns (newly handled, failed)."""
    yt, me, V = YT[who], CFG[who]["channel"], videos(who)
    ids = [v for v in V if v not in done[who]]; new = fail = 0
    pub = [x["id"] for n in range(0, len(ids), 50) for x in yt.videos().list(part="status,snippet", id=",".join(ids[n:n + 50])).execute()["items"]
           if x["status"]["privacyStatus"] == "public" and x["snippet"]["channelId"] == me]
    for v in pub:
        try:
            T = yt.commentThreads().list(part="snippet", videoId=v, maxResults=100, textFormat="plainText").execute()["items"]
            S = [t["snippet"]["topLevelComment"]["snippet"] for t in T]
            if any(s.get("authorChannelId", {}).get("value") == me and CODE in s["textDisplay"] for s in S):
                print(" ", who, v, V[v], "already has it", flush=True)
            else:
                # links are not clickable on Shorts, so point to the channel profile
                tip = 'Link tap nahi ho raha? Channel profile kholo, link wahan hai. ' if 'short' in V[v] else ''
                text = f"🎮 CatchThat download: https://{CODE}\n{tip}Discord se sign in karo (account 7 din purana ho). Mera referral link hai, aap join karke 10 accepted minutes khelte ho to mujhe $4 milte hain. {CFG['ask'].get(V[v], CFG['ask']['default'])} 👇"
                if 'short' in V[v]: text = '👉 LINK MERE PROFILE PAR HAI! Channel ke naam par tap karo, CatchThat link wahin milega.\nYa type karo: https://catchthat.live/i/C0oOeC29\nDiscord se sign in karo (account 7 din purana ho). Mera referral link hai, aap join karke 10 accepted minutes khelte ho to mujhe $4 milte hain. ' + f"{CFG['ask'].get(V[v], CFG['ask']['default'])} 👇"
                if GO: yt.commentThreads().insert(part="snippet", body={"snippet": {"videoId": v, "topLevelComment": {"snippet": {"textOriginal": text}}}}).execute()
                print(" ", who, v, V[v], "commented" if GO else "would comment", f"{now():%H:%M:%S} UTC", flush=True)
            done[who].add(v); new += 1
        except HttpError as e:
            fail += 1; hard.extend([] if out(e) else [v]); print(" ", who, v, V[v], "failed", e.resp.status, e.reason[:120], flush=True)
    return new, fail

def safe(who):
    try: return sweep(who)
    except Exception as e:
        hard.extend([] if out(e) else [who]); print(" ", who, "daily allowance used up, later runs catch up" if out(e) else f"{type(e).__name__} {str(e)[:120]}", flush=True); return 0, 1

slot = next_slot(now() - timedelta(minutes=10))   # a release up to 10 minutes ago still counts as this one
for w in YT: safe(w)
if slot and "--nowait" not in sys.argv and slot - now() < timedelta(minutes=WAIT):
    print("waiting for the release at", slot.isoformat(), flush=True)
    time.sleep(max(0, (slot - now()).total_seconds()))
    if os.environ.get("GITHUB_ACTIONS"): subprocess.run(["git", "pull", "-q"]); CFG = load()
    left, end = set(YT), slot + timedelta(minutes=12)
    while left and now() < end:
        r = {w: safe(w) for w in list(left)}
        left -= {w for w, (n, f) in r.items() if n and not f}
        if left: time.sleep(15)
    hard.clear()
    print("finished; no new public video on:", sorted(left) or "none", flush=True)
else:
    print("next release:", slot.isoformat() if slot else "none left", flush=True)
sys.exit(1 if hard else 0)
