"""Post the owner's CatchThat link comment on each CatchThat video once it is public (GitHub Actions).
Never comments twice: a video that already has a comment with the link from its own channel is skipped.
Video lists: ytposted/catchthat-*.json (PlotPop) and catchcomments.json. Pinning is not possible here (YouTube's API has no pin)."""
import json, os, sys
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

LINK = "https://catchthat.live/i/C0oOeC29"
DRY = "--go" not in sys.argv
CFG = json.loads(Path("catchcomments.json").read_text(encoding="utf-8"))
fail = 0
for who, env in (("plotpop", "YT_COMMENT_PLOTPOP"), ("noodleton", "YT_COMMENT_NOODLETON")):
    if not os.environ.get(env):
        print(who, "no sign-in yet"); continue
    c = Credentials.from_authorized_user_info(json.loads(os.environ[env])); c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    me = yt.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    assert me == CFG[who]["channel"], "wrong channel"
    V = dict(CFG[who]["videos"])
    if who == "plotpop":
        for f in Path("ytposted").glob("catchthat-*.json"):
            V.setdefault(json.loads(f.read_text(encoding="utf-8"))["id"], f.stem.removeprefix("catchthat-"))
    ids = list(V)
    pub = [x["id"] for n in range(0, len(ids), 50) for x in yt.videos().list(part="status,snippet", id=",".join(ids[n:n + 50])).execute()["items"]
           if x["status"]["privacyStatus"] == "public" and x["snippet"]["channelId"] == me]
    print(who, len(ids), "videos,", len(pub), "public")
    for v in pub:
        try:
            T = yt.commentThreads().list(part="snippet", videoId=v, maxResults=100, textFormat="plainText").execute()["items"]
            own = [t for t in T if t["snippet"]["topLevelComment"]["snippet"].get("authorChannelId", {}).get("value") == me
                   and "catchthat.live/i/C0oOeC29" in t["snippet"]["topLevelComment"]["snippet"]["textDisplay"]]
            if own: print(" ", v, V[v], "already has it"); continue
            text = f"🎮 CatchThat download: {LINK}\nDiscord se sign in karo (account 7 din purana ho). Mera referral link hai, aap join karke 10 accepted minutes khelte ho to mujhe $4 milte hain. {CFG['ask'].get(V[v], CFG['ask']['default'])} 👇"
            if DRY: print(" ", v, V[v], "would comment:", text.splitlines()[1][-60:]); continue
            yt.commentThreads().insert(part="snippet", body={"snippet": {"videoId": v, "topLevelComment": {"snippet": {"textOriginal": text}}}}).execute()
            print(" ", v, V[v], "commented")
        except HttpError as e:
            fail += 1; print(" ", v, V[v], "failed", e.resp.status, e.reason[:120])
sys.exit(1 if fail else 0)
