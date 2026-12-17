"""Minimal Bluesky (AT Protocol) video poster, stdlib only. Shared by tools/bluesky_upload.py (PC) and the
GitHub Actions poster (copied to the site repo as tools/bsky_core.py). Never prints the app password or JWTs."""
import json, re, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

ENTRY = "https://bsky.social"
VIDEO = "https://video.bsky.app"


def _req(method, url, body=None, headers=None, raw=False, timeout=300):
    h = dict(headers or {})
    data = None
    if body is not None:
        if raw:
            data = body
        else:
            data = json.dumps(body).encode(); h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")
        if e.code == 409 and "already_exists" in msg:   # same video uploaded before: the error carries the job
            return json.loads(msg)
        raise RuntimeError(f"Bluesky {e.code} at {url.split('?')[0]}: {re.sub(r'eyJ[A-Za-z0-9._-]+', '***', msg)[:400]}")


def login(handle, app_password):
    s = _req("POST", f"{ENTRY}/xrpc/com.atproto.server.createSession", {"identifier": handle, "password": app_password})
    pds = next((x["serviceEndpoint"] for x in s.get("didDoc", {}).get("service", []) if x.get("id") == "#atproto_pds"), ENTRY)
    return {"did": s["did"], "handle": s["handle"], "jwt": s["accessJwt"], "pds": pds.rstrip("/"),
            "email_confirmed": s.get("emailConfirmed")}


def upload_video(sess, data, name):
    host = urllib.parse.urlparse(sess["pds"]).hostname
    auth = _req("GET", f"{sess['pds']}/xrpc/com.atproto.server.getServiceAuth?" + urllib.parse.urlencode(
        {"aud": f"did:web:{host}", "lxm": "com.atproto.repo.uploadBlob", "exp": int(time.time()) + 1800}),
        headers={"Authorization": "Bearer " + sess["jwt"]})["token"]
    job = _req("POST", f"{VIDEO}/xrpc/app.bsky.video.uploadVideo?" + urllib.parse.urlencode({"did": sess["did"], "name": name}),
               data, {"Authorization": "Bearer " + auth, "Content-Type": "video/mp4"}, raw=True, timeout=900)
    job_id = job.get("jobId") or job.get("jobStatus", {}).get("jobId")
    for _ in range(120):
        st = _req("GET", f"{VIDEO}/xrpc/app.bsky.video.getJobStatus?jobId={job_id}")["jobStatus"]
        if st.get("blob"):
            return st["blob"]
        if st.get("state") == "JOB_STATE_FAILED":
            raise RuntimeError(f"Bluesky video processing failed: {st.get('error')}")
        time.sleep(5)
    raise RuntimeError("Bluesky video processing timed out")


def _facets(text):
    out, b = [], text.encode("utf-8")
    for m in re.finditer(r"(?<!\w)#([A-Za-z][A-Za-z0-9_]{1,63})", text):
        start = len(text[:m.start()].encode("utf-8")); end = len(text[:m.end()].encode("utf-8"))
        out.append({"index": {"byteStart": start, "byteEnd": end},
                    "features": [{"$type": "app.bsky.richtext.facet#tag", "tag": m.group(1)}]})
    return out


def post_video(sess, blob, text, alt):
    rec = {"$type": "app.bsky.feed.post", "text": text, "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
           "langs": ["en"], "facets": _facets(text),
           "embed": {"$type": "app.bsky.embed.video", "video": blob, "alt": alt[:1000],
                     "aspectRatio": {"width": 1080, "height": 1920}}}
    r = _req("POST", f"{sess['pds']}/xrpc/com.atproto.repo.createRecord",
             {"repo": sess["did"], "collection": "app.bsky.feed.post", "record": rec}, {"Authorization": "Bearer " + sess["jwt"]})
    return r["uri"], f"https://bsky.app/profile/{sess['handle']}/post/{r['uri'].rsplit('/', 1)[-1]}"


def make_text(title, desc):
    """<= 300 characters: hook title + first description line + 3 hashtags."""
    title = re.sub(r"\s*#shorts\b", "", title, flags=re.I).strip()
    first = next((l.strip() for l in desc.splitlines() if l.strip() and not l.strip().startswith("#")), "")
    tags = " #PlotPop #Animation #PlotTwist"
    room = 300 - len(title) - len(tags) - 2
    if len(first) > room:
        first = first[:max(0, room - 1)].rsplit(" ", 1)[0] + "…"
    return (f"{title}\n\n{first}" if first and room > 20 else title) + "\n" + tags.strip()
