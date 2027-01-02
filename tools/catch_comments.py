"""Post the owner's CatchThat link comment on each CatchThat video the moment it is public (GitHub Actions).
A run reads which videos are scheduled, and if the next release (catchcomments.json "slots", the new channels' own lists, or any
video's own scheduled time) is less than WAIT minutes away it waits for it, then looks every 15 seconds at the videos due then
and comments the moment they are public. Started by the Autopost timer and after each Autopost run.
Never comments twice: a video that already has a comment with the link from its own channel is skipped, and it is written to
catchdone.json so that later runs do not look it up again (every look costs a unit of the Google project's daily allowance,
and three channels share one project). Video lists: ytposted/catchthat-*.json (PlotPop), catchcomments.json, and for the fourth,
fifth and sixth channels their upload lists. Pinning is not possible here (YouTube's API has no pin)."""
import json, os, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from catch_text import comment, comment_en

CODE = "catchthat.live/i/C0oOeC29"
GO, WAIT, ACT = "--go" in sys.argv, 125, bool(os.environ.get("GITHUB_ACTIONS"))
DONE = Path("catchdone.json")
load = lambda: json.loads(Path("catchcomments.json").read_text(encoding="utf-8"))
CFG = load()
now = lambda: datetime.now(timezone.utc)

QS = {w: {datetime.fromisoformat(v["at"]) for v in json.loads(Path(w + "queue.json").read_text(encoding="utf-8"))["videos"]} for w in ("fifth", "sixth") if Path(w + "queue.json").exists()}   # these two post from their own lists, at their own times
ENG = lambda: set(map(datetime.fromisoformat, CFG["slots"].get("english", [])))

def grid(s):
    a, b = (datetime.fromisoformat(x) for x in (CFG["slots"]["first"], CFG["slots"]["last"]))
    return a <= s <= b and not (s - a) % timedelta(hours=CFG["slots"]["hours"])

def next_slot(t):
    a, b = (datetime.fromisoformat(x) for x in (CFG["slots"]["first"], CFG["slots"]["last"]))
    s = a
    while s <= b and s < t: s += timedelta(hours=CFG["slots"]["hours"])
    extra = [x for x in ENG().union(*QS.values()) if x >= t]
    return min(([s] if s <= b else []) + extra, default=None)

YT = {}
for who, env in (("plotpop", "YT_COMMENT_PLOTPOP"), ("noodleton", "YT_COMMENT_NOODLETON"), ("gamerrush", "YT_COMMENT_GAMERRUSH"), ("fourth", "YT_COMMENT_FOURTH"), ("fifth", "YT_COMMENT_FIFTH"), ("sixth", "YT_COMMENT_SIXTH")):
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
for w, ids in (json.loads(DONE.read_text(encoding="utf-8")) if DONE.exists() else {}).items():
    if w in done: done[w] |= set(ids)
VID, DUE, dry = {}, {}, set()   # per channel: its videos, the scheduled ones with their release times; channels whose allowance is used up

def keep():
    """Write the handled videos to the repository, so that no later run looks them up again."""
    if not (GO and ACT): return
    run = lambda *a: subprocess.run(a).returncode
    for _ in range(5):
        run("git", "pull", "-q", "--rebase")
        old = json.loads(DONE.read_text(encoding="utf-8")) if DONE.exists() else {}
        new = {w: sorted(set(old.get(w, [])) | done.get(w, set())) for w in sorted(set(old) | set(done))}
        if new == old: return
        DONE.write_text(json.dumps(new, indent=0) + "\n", encoding="utf-8")
        run("git", "config", "user.name", "plotpop-bot"); run("git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
        run("git", "add", str(DONE)); run("git", "commit", "-q", "-m", "Link comments posted")
        if not run("git", "push", "-q"): return

def videos(who):
    V = dict(CFG[who]["videos"])
    if who == "plotpop":
        for f in Path("ytposted").glob("catchthat-*.json"):
            V.setdefault(json.loads(f.read_text(encoding="utf-8"))["id"], f.stem.removeprefix("catchthat-"))
    if who in ("fourth", "fifth", "sixth"):   # uploaded online a few at a time: find them by title among the channel's own uploads
        T = {n: v["k"] for v in json.loads(Path(who + "queue.json").read_text(encoding="utf-8"))["videos"] for n in (v["title"], v.get("was")) if n}
        for x in YT[who].playlistItems().list(part="snippet", playlistId="UU" + CFG[who]["channel"][2:], maxResults=50).execute()["items"]:
            if x["snippet"]["title"] in T: V.setdefault(x["snippet"]["resourceId"]["videoId"], T[x["snippet"]["title"]])
    W = {x["title"]: x["k"] for x in json.loads(Path("catchswap.json").read_text(encoding="utf-8")) if x["who"] == who} if Path("catchswap.json").exists() else {}
    if W:   # Shorts replaced on 2 Jan: the new videos carry the same titles
        for x in YT[who].playlistItems().list(part="snippet", playlistId="UU" + CFG[who]["channel"][2:], maxResults=50).execute()["items"]:
            if x["snippet"]["title"] in W: V.setdefault(x["snippet"]["resourceId"]["videoId"], W[x["snippet"]["title"]])
    return V

def sweep(who, only=None):
    """Comment on every public video that lacks the link; returns (newly handled, failed). `only`: look at just these videos (one unit)."""
    yt, me = YT[who], CFG[who]["channel"]
    if only is None: VID[who] = videos(who)
    V = VID[who]
    ids = [v for v in (V if only is None else only) if v not in done[who]]; new = fail = 0; pub, due = [], {}
    for n in range(0, len(ids), 50):
        for x in yt.videos().list(part="status,snippet", id=",".join(ids[n:n + 50])).execute()["items"]:
            if x["snippet"]["channelId"] != me: continue
            if x["status"]["privacyStatus"] == "public": pub.append(x["id"])
            elif x["status"].get("publishAt"): due[x["id"]] = datetime.fromisoformat(x["status"]["publishAt"].replace("Z", "+00:00"))
    if only is None: DUE[who] = due
    for v in pub:
        try:
            T = yt.commentThreads().list(part="snippet", videoId=v, maxResults=100, textFormat="plainText").execute()["items"]
            S = [t["snippet"]["topLevelComment"]["snippet"] for t in T]
            if any(s.get("authorChannelId", {}).get("value") == me and CODE in s["textDisplay"] for s in S):
                print(" ", who, v, V[v], "already has it", flush=True)
            else:
                text = comment_en('short' in V[v]) if V[v].startswith('en-') else comment('short' in V[v], CFG['ask'].get(V[v], '' if 'short' in V[v] else CFG['ask']['default']))   # links are not clickable on Shorts, so those point to the profile
                if GO: yt.commentThreads().insert(part="snippet", body={"snippet": {"videoId": v, "topLevelComment": {"snippet": {"textOriginal": text}}}}).execute()
                print(" ", who, v, V[v], "commented" if GO else "would comment", f"{now():%H:%M:%S} UTC", flush=True)
            done[who].add(v); new += 1
        except HttpError as e:
            fail += 1; hard.extend([] if out(e) else [v]); print(" ", who, v, V[v], "failed", e.resp.status, e.reason[:120], flush=True)
            if out(e): dry.add(who); break
    return new, fail

def safe(who, only=None):
    try: return sweep(who, only)
    except Exception as e:
        hard.extend([] if out(e) else [who]); dry.update([who] if out(e) else []); print(" ", who, "daily allowance used up, later runs catch up" if out(e) else f"{type(e).__name__} {str(e)[:120]}", flush=True); return 0, 1

slot = next_slot(now() - timedelta(minutes=10))   # a release up to 10 minutes ago still counts as this one
for w in YT: safe(w)
soon = min((x for w in DUE for x in DUE[w].values() if x > now() - timedelta(minutes=10)), default=None)   # the next release really scheduled, on any channel
if soon and (not slot or soon < slot): slot = soon
keep()
if slot and "--nowait" not in sys.argv and slot - now() < timedelta(minutes=WAIT):
    print("waiting for the release at", slot.isoformat(), flush=True)
    time.sleep(max(0, (slot - now()).total_seconds()))
    if ACT: subprocess.run(["git", "pull", "-q", "--rebase"]); CFG = load()
    for w in YT:
        if w not in dry: safe(w)   # the lists again: videos uploaded while waiting, and anything public already gets its comment here
    left = {w: [v for v, x in DUE.get(w, {}).items() if abs(x - slot) <= timedelta(minutes=10) and v not in done[w]] for w in YT}   # only the videos due now are watched
    left = {w: ids for w, ids in left.items() if ids and w not in dry}
    print("due now:", {w: len(ids) for w, ids in left.items()} or "already public or none", flush=True)
    end = slot + timedelta(minutes=12)
    while left and now() < end:
        time.sleep(15 if now() < slot + timedelta(minutes=3) else 45)
        for w in list(left):
            safe(w, left[w])
            left[w] = [v for v in left[w] if v not in done[w]]
            if not left[w] or w in dry: del left[w]
    hard.clear()
    print("finished; not public in time:", {w: ids for w, ids in left.items()} or "none", flush=True)
else:
    print("next release:", slot.isoformat() if slot else "none left", flush=True)
keep()
sys.exit(1 if hard else 0)
