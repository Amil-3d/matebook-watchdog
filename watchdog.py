"""Off-site watchdog for Amil's assistant bot.

The Inkbox webhook decides which copy is live: the MateBook runs only while a webhook for its own
URL exists (its container waits for it, and a timer on the MateBook stops the bot within a minute
once it is gone). Render runs only while its service is resumed.

  python watchdog.py check      health check; fail over to Render if the MateBook stays down ~8 min
  python watchdog.py render     switch to Render now
  python watchdog.py matebook   switch back to the MateBook now
"""
import os, sys, time
import requests
from inkbox import Inkbox

MATEBOOK = os.environ["MATEBOOK_URL"].rstrip("/")
RENDER_SERVICE = os.environ["RENDER_SERVICE_ID"]
RENDER_KEY = os.environ.get("RENDER_API_KEY", "")
MY_NUMBER = os.environ["MY_NUMBER"]
HANDLE = os.environ.get("AGENT_HANDLE", "amils-assistant")
TRIES, WAIT = 8, 60          # 8 failed checks a minute apart before failing over

ib = Inkbox(api_key=os.environ["INKBOX_API_KEY"])
ident = ib.get_identity(HANDLE)


def say(msg):
    print(msg, flush=True)


def text(msg):
    try:
        ident.send_imessage(to=MY_NUMBER, text="🛠 Watchdog: " + msg)
    except Exception as error:
        say("text failed: " + repr(error)[:200])


def subs():
    return list(ib.webhooks.subscriptions.list(agent_identity_id=ident.id))


def matebook_live():
    return any(s.url == MATEBOOK + "/webhook" for s in subs())


def healthy():
    try:
        r = requests.get(MATEBOOK + "/", timeout=20)
        return r.status_code == 200 and "awake" in r.text
    except requests.RequestException as error:
        say("health: " + type(error).__name__)
        return False


def render(action):
    # action: suspend | resume | None (read state)
    if not RENDER_KEY:
        raise SystemExit("RENDER_API_KEY secret is missing")
    h = {"Authorization": "Bearer " + RENDER_KEY, "Accept": "application/json"}
    base = "https://api.render.com/v1/services/" + RENDER_SERVICE
    if action:
        r = requests.post(base + "/" + action, headers=h, timeout=30)
    else:
        r = requests.get(base, headers=h, timeout=30)
    r.raise_for_status()
    return r.json().get("suspended") if not action else action


def drop(part):
    for s in subs():
        if part in s.url:
            ib.webhooks.subscriptions.delete(s.id)
            say("removed webhook " + s.url)


def to_render(why):
    drop(MATEBOOK)                  # the MateBook stops itself within a minute
    time.sleep(90)                  # let it stop before Render starts its timers
    render("resume")                # Render registers its own webhook on start
    say("Render resumed")
    text(why + " Render is taking over now (live in a few minutes). "
         "When the MateBook is fixed, run the Switch workflow with target matebook.")


def to_matebook():
    # The MateBook's bot is stopped while Render is live; its timer starts it within a minute of
    # seeing its webhook again. If it never comes up, the scheduled check fails over again.
    render("suspend")
    time.sleep(20)
    drop("onrender.com")
    ib.webhooks.subscriptions.create(url=MATEBOOK + "/webhook", event_types=["imessage.received"],
                                     agent_identity_id=ident.id, auth_token=os.environ["TICK_TOKEN"])
    say("MateBook webhook added; waiting for it to start")
    for _ in range(18):
        time.sleep(10)
        if healthy():
            say("MateBook is answering")
            text("switched back to the MateBook. Render is suspended again as the backup.")
            return
    text("Render is suspended, but the MateBook has not answered after 3 minutes. "
         "If it stays down, the watchdog moves you back to Render on its own.")
    raise SystemExit("MateBook did not come up")


def check():
    if not matebook_live():
        say("MateBook is not the live copy (already on Render); nothing to do")
        return
    for i in range(TRIES):
        if healthy():
            say("MateBook OK" + (" after %d failed checks" % i if i else ""))
            return
        say("MateBook check %d/%d failed" % (i + 1, TRIES))
        if i < TRIES - 1:
            time.sleep(WAIT)
    if not matebook_live():         # someone switched while we waited
        return
    to_render("the MateBook bot has not answered for about %d minutes." % TRIES)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "check":
        check()
    elif cmd == "render":
        to_render("switching to Render as you asked.")
    elif cmd == "matebook":
        to_matebook()
    elif cmd == "status":
        say("MateBook live: %s, healthy: %s, Render suspended: %s" % (matebook_live(), healthy(), render(None)))
