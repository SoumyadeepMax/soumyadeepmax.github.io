"""Dailymotion API v2 helpers (stdlib only, shared by the PC uploader and the cloud poster). Never prints secrets."""
import json, re, urllib.error, urllib.parse, urllib.request, uuid
from pathlib import Path

API = "https://api.dailymotion.com/v2"
UA = {"User-Agent": "PlotPop-uploader/1.0"}


def _req(url, data=None, headers=None, method=None, timeout=600):
    h = dict(UA, **(headers or {}))
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            body = resp.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Dailymotion HTTP {e.code} on {url.split('?')[0]}: {e.read()[:400].decode('utf-8', 'replace')}")
    return json.loads(body) if body else {}


def token(key, secret):
    data = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": key, "client_secret": secret,
                                   "scope": "video.manage"}).encode()
    return _req("https://oauth2.dailymotion.com/v2/token", data,
                {"Content-Type": "application/x-www-form-urlencoded"})["access_token"]


def _auth(tok, extra=None):
    return dict({"Authorization": f"Bearer {tok}"}, **(extra or {}))


def profile_id(tok):
    errs = []
    for path in ("/profiles", "/me/profiles", "/me"):
        try:
            r = _req(API + path, headers=_auth(tok))
        except RuntimeError as e:
            errs.append(str(e)); continue
        items = r.get("list") or r.get("items") or r.get("data") or ([r] if isinstance(r, dict) else [])
        for it in items if isinstance(items, list) else []:
            pid = it.get("id") or it.get("profile_id") if isinstance(it, dict) else None
            if pid:
                return pid
        errs.append(f"{path}: {json.dumps(r)[:300]}")
    raise RuntimeError("Couldn't find the Dailymotion profile id. " + " | ".join(errs))


def clean(title, desc):
    t = re.sub(r"\s*#Shorts\b", "", title).strip()[:255]
    tags = [w.lstrip("#") for w in re.findall(r"#\w+", desc) if w.lower() != "#shorts"][:10]
    return {"title": t, "description": desc[:3000], "tags": tags}


def _multipart(path):
    b = uuid.uuid4().hex
    head = (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{Path(path).name}\"\r\n"
            "Content-Type: video/mp4\r\n\r\n").encode()
    return head + Path(path).read_bytes() + f"\r\n--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


def post(tok, profile, video, m, visibility="public"):
    s = _req(API + "/files/upload_sessions", b"", _auth(tok), method="POST")
    body, ctype = _multipart(video)
    up = _req(s["upload_url"], body, {"Content-Type": ctype}, method="POST", timeout=1800)
    file_url = up.get("url") or up.get("file_url")
    if not file_url:
        raise RuntimeError(f"Upload gave no file url: {json.dumps(up)[:300]}")
    payload = {"title": m["title"], "description": m["description"], "visibility": visibility, "is_for_kids": False,
               "source": {"file_url": file_url}}
    if m.get("tags"):
        payload["tags"] = m["tags"]
    r = _req(f"{API}/profiles/{profile}/videos", json.dumps(payload).encode(),
             _auth(tok, {"Content-Type": "application/json"}), method="POST")
    vid = r.get("video_id") or r.get("id")
    return vid, f"https://www.dailymotion.com/video/{vid}"
