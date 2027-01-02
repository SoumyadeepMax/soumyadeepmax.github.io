"""Texts for the CatchThat videos, one place (owner, 1 Jan 2027): the app's name is not shown (people search it and skip the referral link), and the download only works on a PC."""
import re
LINK = "https://catchthat.live/i/C0oOeC29"
PC = "💻 Download sirf Windows PC par hota hai. Phone se khola? 'Send to my PC' dabao aur link apne PC par bhejo."

def clean(d):
    """A video description without the app's name, with the PC note under the link."""
    d = d.replace("🎮 CatchThat download: ", "🎮 Download link: ").replace(", CatchThat link wahin hai", ", link wahin hai").replace("CatchThat ke Discord ke hisaab se", "App ke Discord ke hisaab se").replace("#CatchThat ", "")
    d = d.replace("CatchThat app har game", "Ye app har game").replace("CatchThat par khelne", "App par khelne").replace("CatchThat", "Ye app")
    return d if PC in d else d.replace("Download link: " + LINK, "Download link: " + LINK + "\n" + PC, 1)

def comment_en(short):
    """For the English videos (keys that start with en-)."""
    pc = "💻 The download only works on a Windows PC. On a phone? Tap 'Send to my PC'."
    tail = "Sign in with Discord (account at least 7 days old). This is my referral link: if you join and play 10 accepted minutes, I get $4."
    return (f"👉 THE LINK IS ON MY PROFILE! Tap my channel name to find it.\nOr type it: {LINK}" if short else f"🎮 Download link: {LINK}") + f"\n{pc}\n{tail}"

def comment(short, ask):
    tail = "Discord se sign in karo (account 7 din purana ho). Mera referral link hai, aap join karke 10 accepted minutes khelte ho to mujhe $4 milte hain."
    if short: return f"👉 LINK MERE PROFILE PAR HAI! Channel ke naam par tap karo, link wahin milega.\nYa type karo: {LINK}\n{PC}\n{tail}" + (f" {ask} 👇" if ask else "")
    return f"🎮 Download link: {LINK}\n{PC}\n{tail} {ask} 👇"
