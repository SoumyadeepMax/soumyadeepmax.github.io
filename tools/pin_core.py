"""Minimal Pinterest API v5 video-pin poster, stdlib only. Shared by tools/pinterest_upload.py (PC) and the cloud
poster (copied to the site repo as tools/pin_core.py). Never prints tokens or the app secret."""
import base64, json, os, re, time, urllib.error, urllib.parse, urllib.request, uuid

API = os.environ.get("PIN_API", "https://api.pinterest.com/v5")


def _req(method, url, token=None, body=None, form=None, basic=None, raw=None, ctype=None, timeout=300):
    h = {}
    if token: h["Authorization"] = "Bearer " + token
    if basic: h["Authorization"] = "Basic " + base64.b64encode(basic.encode()).decode()
    data = None
    if body is not None: data = json.dumps(body).encode(); h["Content-Type"] = "application/json"
    if form is not None: data = urllib.parse.urlencode(form).encode(); h["Content-Type"] = "application/x-www-form-urlencoded"
    if raw is not None: data = raw; h["Content-Type"] = ctype
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            return json.loads(b) if b and b[:1] in b"{[" else {}
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"Pinterest {e.code} at {url.split('?')[0]}: {re.sub(r'pin[a-z]{1,3}_[A-Za-z0-9._-]+', '***', msg)[:400]}")


def exchange(client_id, secret, code, redirect):
    return _req("POST", f"{API}/oauth/token", basic=f"{client_id}:{secret}",
                form={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect, "continuous_refresh": "true"})


def refresh(client_id, secret, refresh_token):
    return _req("POST", f"{API}/oauth/token", basic=f"{client_id}:{secret}",
                form={"grant_type": "refresh_token", "refresh_token": refresh_token, "continuous_refresh": "true"})


def me(token):
    return _req("GET", f"{API}/user_account", token)


def board(token, name="PlotPop Animated Stories"):
    items = _req("GET", f"{API}/boards?page_size=100", token).get("items", [])
    for b in items:
        if b["name"].lower() == name.lower():
            return b["id"]
    return _req("POST", f"{API}/boards", token, {"name": name, "privacy": "PUBLIC",
                "description": "Small stories. Big twists. Original animated short stories by PlotPop."})["id"]


def upload_video(token, data, name):
    m = _req("POST", f"{API}/media", token, {"media_type": "video"})
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in m["upload_parameters"].items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                 f'Content-Type: video/mp4\r\n\r\n'.encode() + data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    _req("POST", m["upload_url"], raw=b"".join(parts), ctype=f"multipart/form-data; boundary={boundary}", timeout=900)
    for _ in range(120):
        st = _req("GET", f"{API}/media/{m['media_id']}", token)
        if st.get("status") == "succeeded":
            return m["media_id"]
        if st.get("status") == "failed":
            raise RuntimeError("Pinterest video processing failed")
        time.sleep(5)
    raise RuntimeError("Pinterest video processing timed out")


def create_pin(token, board_id, media_id, title, description, link=None):
    body = {"board_id": board_id, "title": title[:100], "description": description[:800],
            "media_source": {"source_type": "video_id", "media_id": media_id, "cover_image_key_frame_time": 2}}
    if link: body["link"] = link
    p = _req("POST", f"{API}/pins", token, body)
    return p["id"], f"https://www.pinterest.com/pin/{p['id']}/"


def make_text(title, desc):
    title = re.sub(r"\s*#shorts\b", "", title, flags=re.I).strip()
    lines = [l.strip() for l in desc.splitlines() if l.strip() and not l.strip().startswith("#")]
    body = " ".join(lines[:2])
    return title, (body + "\n\n#PlotPop #Animation #ShortStory #PlotTwist #Cartoon").strip()
