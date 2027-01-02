"""CatchThat reels on @noodletontown (2 Jan 2027): the same poster as PlotPop's, with Noodleton's sign-in and its own folders
nqueue/ and nposted/. Started by tools/autopost.py at each reel's due time. The token is never printed."""
import json, os, runpy, sys, urllib.parse, urllib.request
tok, uid = os.environ["N_IG_TOKEN"], "17841451570192108"
me = json.load(urllib.request.urlopen("https://graph.facebook.com/v23.0/" + uid + "?" + urllib.parse.urlencode({"fields": "username", "access_token": tok}), timeout=60))
if me.get("username") != "noodletontown": sys.exit("wrong Instagram account")
os.environ.update(IG_TOKEN=tok, IG_USER_ID=uid, IG_QUEUE="nqueue", IG_POSTED="nposted")
runpy.run_path("tools/ig_cloud_post.py", run_name="__main__")
