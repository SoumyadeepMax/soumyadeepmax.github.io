"""Answer viewers' questions on the CatchThat videos of all six channels (GitHub Actions, about hourly).
Kept narrow on purpose, because mass link replies break YouTube's spam rules: only CatchThat videos, only comments that ask something
we have a true answer to, one reply per person per video, at most MAX per channel per run, never to our own channels or comments with links."""
import json, os, re, sys, zlib
from datetime import datetime, timedelta, timezone

LINK, MAX, GO = "https://catchthat.live/i/C0oOeC29", 5, "--go" in sys.argv
WHO = {"plotpop": "UCboSDCOTc9hdqTETN9szHfw", "noodleton": "UCjeSQ0pP_QOBea1WO9Zkxsw", "gamerrush": "UCijdPCsULnHkpu5pasxsn8w", "fourth": "UCFx-E6UcX3shY7-FYRKAslw", "fifth": "UC57PaAOreSrOtpbyQ-A7nZQ", "sixth": "UCGOmqVjSUqjL5QhpS2TII6g"}
RUDE = re.compile(r"https?://|www\.|t\.me|telegram|whatsapp|\b(mc|bc|bkl|chutiya|madarchod|bhenchod|fuck|bitch)\b", re.I)
# problems of people who already have the app come first: the owner's own answers, without the link. None = leave it to the owner
HELP = "https://discord.com/invite/hyNdfSJdfD"   # CatchThat's Discord, from the owner 1 Jan 2027
FIX = [
 # reports of harm, non-payment or copyright never get a sales answer or the link: the owner reads them (2 Jan 2027, a viewer who said his accounts were stolen got the link)
 (r"\b(hack\w*|stol\w*|steal\w*|theft|chori|virus\w*|malware|trojan|compromised|phish\w*|lost (my|all)|accounts? (is |are )?(gone|lost)|without (my )?permission|copyright|delete this video)\b|हैक|चोरी|वायरस", None),
 (r"\b(it'?s|its|is|this|totally|definitely|ye|yeh)\b[^?]*\b(fake|scam\w*|fraud)\b[^?]*$|don'?t (trust|waste)|\b(got nothing|no payout|not? (get|got|paid|pay)|didn'?t (get|pay)|0 dollars?)\b", None),
 (r"\b(download|install)\b.*\b(not|nahi|nhi|isn'?t|can'?t|problem|issue|error)\b|\b(not|nahi|nhi|can'?t)\b.*\b(download|install)\b|send to (my )?pc", "Download button sirf Windows PC par chalta hai. Phone par 'Send to my PC' dabao, link apne PC par bhejo aur wahan se download karo."),
 (r"\b(proof|screenshot|payment proof)\b|प्रूफ", None),
 (r"\bearn\b.*\b(unavailable|not (available|working)|nahi|nhi|error|disabled?)\b", "Discord se sign in karo, account kam se kam 7 din purana hona chahiye. Naya account hai to purana Discord account use karo ya 7 din wait karo. Agar kisi aur tareeke se sign in kiya tha, to app uninstall karke dobara Discord se sign in karo."),
 (r"\b(reject\w*|ban(ned)?|afk|bot(ting)?|not accepted)\b", f"Genuine gameplay hona chahiye, AFK ya bot se session accept nahi hota. Phir bhi problem ho to app ke Discord par poochho: {HELP}"),
 (r"\b(recording|session|detect\w*)\b.*\b(not|nahi|nhi|isn'?t|no|fix|problem|issue|error)\b|\b(not|nahi|nhi|isn'?t)\b.*\b(recording|detect\w*)\b", "Game official hona chahiye, Steam ya Epic se. Pirated game detect nahi hota. Automatic recording on rakho, aur game band karne ke baad upload hone tak thoda wait karo."),
 (r"\b(money|paisa|paise|payment|balance)\b.*\b(not|nahi|nhi|isn'?t|didn'?t|pending|show)\b", f"Submit ke baad session check hota hai, lagbhag 24 ghante lag sakte hain. Uske baad bhi na dikhe to app ke Discord par poochho: {HELP}"),
 (r"\b(error|problem|issue|bug|crash\w*|not working)\b", f"Iske liye app ke Discord par poochho, wahan help mil jayegi: {HELP}"),
]
# first match wins; every answer is a fact from CatchThat's own site or the owner
R = [
 (r"\b(bonus|weekly|10 ?(hours?|hrs?|ghante))\b|बोनस", ["Hafte mein 10 accepted hours poore karne par $3 extra milta hai. Hafta Sunday ko khatam hota hai, offer app mein check kar lena."]),
 (r"\b(steam|epic|xbox|game ?pass|pirated|crack\w*)\b", ["Game official hona chahiye, Steam ya Epic wala chalta hai. Pirated game detect nahi hota."]),
 (r"\b(re-?install|already (installed|downloaded|have))\b", ["Referral tabhi count hota hai jab app referral link se install ho."]),
 (r"\b(scam\w*|fraud|fake|real|legit|genuine|asli|nakli|trust\w*|bharosa|safe|sach|jhooth?|paisa milta|paise milte)\b|फ्रॉड|असली|नकली|फेक", ["Mujhe ye app legit lagta hai. Bas kamai ki guarantee nahi hai, har session check hota hai, aur recordings research/AI ke liye share ho sakti hain, isliye privacy policy padh lena."]),
 (r"\b(mobile|phone|android|ios|iphone|mac|laptop|controller|ps[45]|xbox)\b|मोबाइल|फोन", ["Abhi sirf Windows 10/11 PC ya laptop par chalta hai, keyboard aur mouse ke saath. Phone se link khola ho to 'Send to my PC' dabao aur link apne PC par bhejo."]),
 (r"\b(upi|bank|withdraw\w*|cash ?out|payout|payment|whop|paytm|gpay)\b|यूपीआई|बैंक|पेमेंट", ["Submit aur check ke baad, lagbhag 24 ghante mein. Cash out $10 poore hone par Whop mein hota hai. Whop mein KYC karke apna bank add karo. Direct UPI abhi nahi hai."]),
 (r"\b(discord|sign ?in|login|log in)\b|डिस्कॉर्ड|लॉगिन", ["Hamesha Discord se hi sign in karo. Account kam se kam 7 din purana hona chahiye, warna Earn nahi chalega. Naya hai to purana account use karo ya 7 din wait karo."]),
 (r"\b(which|konsa|kaunsa|konse|kaunse|kon ?si|kaunsi)\b.*\bgames?\b|\b(rate|rates|per hour|kitna|kitne|how much)\b|कितना|कितने|कौन ?सा", ["Rate game ke hisaab se $0.30 se $3 per accepted hour hai. $3 wale games mein quest ya mission zaroori hai."]),
 (r"\b(link|download|install|website|app ?name|app ka naam|referral|invite|code)\b|लिंक|डाउनलोड", ["Ye raha link. Download button sirf PC par chalta hai, phone par 'Send to my PC' dabao. Discord se hi sign in karna."]),
 (r"\b(how (to|do|can|does)|kaise|kese|start|join|setup|help|batao|bata do)\b|कैसे|बताओ", ["PC par link kholke app download karo (phone par 'Send to my PC' dabao), Discord se sign in karo, Earn on karo, game khelo aur recording submit karo."]),
]
# the same answers for the English videos, in the same order
FIX_EN = [None, None, "The download button only works on a Windows PC. On a phone, tap 'Send to my PC' and download it there.", None,
 "Sign in with Discord, on an account at least 7 days old. If yours is new, use an older one or wait 7 days. If you signed in another way, uninstall the app and sign in again with Discord.",
 f"It has to be real gameplay. AFK or bot sessions are not accepted. If it still happens, ask on the app's Discord: {HELP}",
 "The game has to be an official one from Steam or Epic. Keep automatic recording on, and after closing the game wait a little for the upload.",
 f"Each session is checked after you submit it, which can take about 24 hours. If it still doesn't show, ask on the app's Discord: {HELP}",
 f"Please ask on the app's Discord, they can help with that: {HELP}"]
R_EN = ["10 accepted hours in a week pays $3 extra. The week ends on Sunday; check the offer in the app.",
 "It has to be an official game, from Steam or Epic.",
 "The referral only counts when the app is installed from the referral link.",
 "It has paid me, and I think it's legit. But earnings are not guaranteed, every session is checked, and recordings can be shared for research/AI, so read the privacy policy first.",
 "Right now it only works on a Windows 10/11 PC or laptop, with keyboard and mouse. If you opened the link on a phone, tap 'Send to my PC'.",
 "After a session is submitted and checked (about 24 hours), you can cash out from $10 to Whop. Add your bank there after its ID check.",
 "Always sign in with Discord. The account must be at least 7 days old, or Earn won't work.",
 "It depends on the game: $0.30 to $3 per accepted hour. The $3 games need story or side quests.",
 "Here's the link. The download only works on a PC; on a phone, tap 'Send to my PC'. Sign in with Discord.",
 "Open the link on a PC and download the app, sign in with Discord, turn on Earn, play, then submit the recording."]
assert len(FIX_EN) == len(FIX) and len(R_EN) == len(R) and all((a is None) == (b[1] is None) for a, b in zip(FIX_EN, FIX))
HELLO = ["Shukriya poochne ke liye!", "Achha sawaal!", "Thanks for asking!"]
END = ["Mera referral link: {l}", "Link (mera referral hai): {l}", "Yahan se join kar sakte ho, mera referral link hai: {l}"]

def answer(text, seed, short, en=False):
    t = text.strip()
    if not t or RUDE.search(t): return None
    for i, (pat, a) in enumerate(FIX):
        if re.search(pat, t, re.I | re.S): return FIX_EN[i] if en else a
    for i, (pat, a) in enumerate(R):
        if re.search(pat, t, re.I):
            if en: return f"Thanks for asking! {R_EN[i]} My referral link: {LINK}" + (" (links can't be tapped on Shorts, so it's on my profile too)" if short else "")
            n = zlib.crc32(seed.encode())
            return f"{HELLO[n % 3]} {a[0]} {END[n // 3 % 3].format(l=LINK)}" + (" (Shorts par link tap nahi hota, channel profile mein bhi hai)" if short else "")
    return None

def run(who, tok):
    from google.oauth2.credentials import Credentials; from google.auth.transport.requests import Request; from googleapiclient.discovery import build
    c = Credentials.from_authorized_user_info(json.loads(tok)); c.refresh(Request())
    yt, me = build("youtube", "v3", credentials=c, cache_discovery=False), WHO[who]
    assert yt.channels().list(part="id", mine=True).execute()["items"][0]["id"] == me, "wrong channel"
    T = yt.commentThreads().list(part="snippet,replies", allThreadsRelatedToChannelId=me, order="time", maxResults=100, textFormat="plainText").execute()["items"]
    aid = lambda s: s.get("authorChannelId", {}).get("value")
    fresh = lambda top: datetime.fromisoformat(top["publishedAt"].replace("Z", "+00:00")) > datetime.now(timezone.utc) - timedelta(days=3)
    if not any(aid(t["snippet"]["topLevelComment"]["snippet"]) not in WHO.values() and fresh(t["snippet"]["topLevelComment"]["snippet"]) for t in T):
        print(who, "no viewer comment in the last 3 days", flush=True); return   # the list of videos (up to 4 units of the daily allowance) is read only when there is something to answer
    V, EN, page = {}, set(), None
    for _ in range(4):
        r = yt.playlistItems().list(part="snippet", playlistId="UU" + me[2:], maxResults=50, pageToken=page).execute()
        V.update({x["snippet"]["resourceId"]["videoId"]: x["snippet"]["title"] for x in r["items"] if LINK in x["snippet"]["description"]})
        EN |= {x["snippet"]["resourceId"]["videoId"] for x in r["items"] if "This is my referral link" in x["snippet"]["description"]}
        page = r.get("nextPageToken")
        if not page: break
    todo, had, sent = [], set(), 0
    for t in T:
        s = t["snippet"]; top = s["topLevelComment"]["snippet"]; v = s.get("videoId")
        if v not in V or aid(top) in WHO.values(): continue
        reps = [x["snippet"] for x in t.get("replies", {}).get("comments", [])]
        if s["totalReplyCount"] > len(reps): reps = [x["snippet"] for x in yt.comments().list(part="snippet", parentId=t["id"], maxResults=100).execute()["items"]]
        if any(aid(x) == me for x in reps): had.add((aid(top), v)); continue
        if s.get("canReply") and fresh(top): todo.append((t["id"], v, top))
    print(who, len(V), "CatchThat videos,", len(todo), "unanswered viewer comments", flush=True)
    for cid, v, top in reversed(todo):
        a = answer(top["textDisplay"], cid, "#shorts" in V[v].lower(), v in EN)
        if not a or (aid(top), v) in had or sent >= MAX: continue
        if GO: yt.comments().insert(part="snippet", body={"snippet": {"parentId": cid, "textOriginal": a}}).execute()
        had.add((aid(top), v)); sent += 1
        print("  replied" if GO else "  would reply", v, "|", a[:90] if not os.environ.get("GITHUB_ACTIONS") else "", flush=True)

if __name__ == "__main__":
    bad = 0
    REST = json.load(open("allowance.json")) if os.path.exists("allowance.json") else {}   # channels whose Google allowance is nearly used up: the link comments come first
    for w in WHO:
        if REST.get(w) and datetime.now(timezone.utc) < datetime.fromisoformat(REST[w]): print(w, "resting until", REST[w], flush=True); continue
        tok = os.environ.get("YT_COMMENT_" + w.upper())
        if not tok: print(w, "no sign-in"); continue
        try: run(w, tok)
        except Exception as e: bad = bad or int("quota" not in str(e).lower()); print(w, type(e).__name__, str(e)[:160], flush=True)
    sys.exit(bad)
