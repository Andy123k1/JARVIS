"""Run JARVIS's perception readers on the fictional perception set and print their readings.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed, then for each message in
benchmarks/perception_set.json (embedded below at the commit that ships this file):

  installed  the live mood call (recent conversation as the Pilot frames it) and the live intent
             call (latest message only), with the live settings
  candidate  one contextual reading that adds intensity, what the user wants from the reply, and
             sarcasm, beside the live fields so it could replace the mood call; its wording was
             drawn only from the odd-numbered (tuning) items
  candidate2 the same fields, reworded from the first run's tuning-half misses only: intensity
             starts low, mood needs visible feeling words, support only when the user says they
             feel bad and asks for nothing, a described problem wants advice, venting wants to be
             heard, and confidence is high only when the feeling is named or unmistakable

The owner's labels are not used here and never leave his private sheet: the readings are scored
locally with benchmarks/perception_score.py. Settings: JARVIS_ARMS, JARVIS_MODEL, JARVIS_OLLAMA_URL.

  candidate4 with EXAMPLES_ALL = True in the prefix: all of items 1-60 as examples, judged on the
             fresh batch (61-100) only; candidate3 still uses only the odd-numbered ones
  candidate3 candidate2's wording plus the owner's own labels on the odd-numbered (tuning) items as
             worked examples. Those labels are private, so they are never in this file: they come
             from a private prefix that defines EXAMPLES = {"<odd id>": [mood, intensity, want,
             sarcastic]}, piped in ahead of this script. Even-numbered items are refused as examples,
             so the held-out half stays out of the prompt. The arm runs only when EXAMPLES is given.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, time, types
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
OPTIONS = {"num_ctx": 12228, "temperature": 0, "seed": 17}

CANDIDATE_PROMPT = (
    "Read how the user feels and what they want from JARVIS's next reply. Use the recent conversation for"
    " context: the same words can mean the opposite after good or after bad news. Judge the tone, not the topic."
    " mood: neutral: plain, no clear emotional tone. upbeat: pleased, excited or positive, including a cheerful"
    " greeting. playful: joking, teasing or inviting banter, including making light of a mishap. curt: terse or"
    " cold, wants less chat, or brushes off JARVIS's humour. frustrated: annoyed at a problem or at JARVIS."
    " stressed: under time pressure or worried about a risk. low: tired, worn out, down or having a rough day;"
    " being worn out or ready to give up is low rather than frustrated unless the message shows annoyance."
    " intensity: how strongly that mood shows. low: mild or in the background, as in a calm remark or a plain"
    " greeting. medium: clearly noticeable. high: strong, such as shouting, threats, panic or being at the end"
    " of one's rope. need: the reply the user wants. answer: a straight answer. advice: advice or steps."
    " action: JARVIS to check or do something. support: reassurance. space: to be left alone or kept brief."
    " banter: a light reply in kind, for greetings, small talk, good news and jokes. heard: acknowledgement"
    " without fixing anything. sarcastic: true when the words mean the opposite of what they say, judged"
    " against the conversation. confidence: how sure you are of the mood. openness: how open the user is to"
    " chat and humour (closed, neutral or open).")
CANDIDATE2_PROMPT = (
    "Read how the user feels and what they want from JARVIS's next reply. Use the recent conversation for"
    " context: the same words can mean the opposite after good or after bad news. Judge the tone of the words,"
    " not the topic: a problem mentioned calmly is still neutral. Most messages are neutral or mild."
    " mood: neutral: plain, no visible feeling, including plain questions, requests, instructions to JARVIS,"
    " statements and anecdotes told without jokes or feeling words. upbeat: pleased, excited or positive,"
    " including a cheerful greeting, thanks or praise. playful: joking, teasing or inviting banter, including"
    " making light of a mishap or of slow progress. curt: a terse brush-off, such as a one-word reply to"
    " JARVIS's joke or 'fine, whatever'. frustrated: annoyance shown in the words, such as 'again', 'third"
    " time', swearing, threats, or wanting to vent about something that went wrong. stressed: under time"
    " pressure or worried about a risk or damage. low: tired, worn out, down, ready to give up or having a"
    " rough day."
    " intensity: start from low. low: calm, mild or in the background; a short question, a plain greeting,"
    " a joke or a passing remark is low. medium: the feeling is stated or clearly shown, such as 'long day',"
    " 'exhausted', 'third time this week' or 'about done'. high: only for shouting in capitals, threats,"
    " panic, danger or a deadline of minutes."
    " need: the reply the user wants. answer: a straight answer to a question, or simply moving on. advice:"
    " advice or steps; any problem the user describes or asks about, even angrily or sarcastically, wants"
    " advice unless they ask JARVIS to do something. action: JARVIS to check, do or change something,"
    " including 'anything I should know', an urgent fix, or an instruction about how JARVIS behaves."
    " support: reassurance, only when the user says they feel bad and asks for nothing else. space: to be"
    " left alone or kept brief. banter: a light reply in kind, for greetings, small talk, good news, thanks,"
    " praise and jokes. heard: acknowledgement without fixing anything, when the user vents, sighs or tells"
    " how their day went and asks nothing. sarcastic: true when the words mean the opposite of what they say,"
    " judged against the conversation, including mock praise of a failure such as 'peak technology'."
    " confidence: high only when the user names the feeling or it is unmistakable; otherwise low."
    " openness: how open the user is to chat and humour (closed, neutral or open).")
NEEDS = ("answer", "advice", "action", "support", "space", "banter", "heard")


OWNER_WANT = {"a straight answer": "answer", "advice or steps": "advice", "JARVIS to do something": "action",
              "support": "support", "to be left alone": "space", "banter": "banter", "just to be heard": "heard"}


def framed_item(ns, item):
    messages = [{"role": role, "content": text} for role, text in item["context"]]
    messages.append({"role": "user", "content": item["message"]})
    return ns["recent_context"](messages) or item["message"]


FRESH_FROM = 61  # items 61 and up are the fresh held-out batch: never examples


def examples_block(ns, examples, allow_even=False):
    """The owner's labels as worked examples. Refuses the fresh batch always, and the even (held-out) half of
    items 1-60 unless allow_even (EXAMPLES_ALL = True in the private prefix, scored on the fresh batch only)."""
    by_id = {str(item["id"]): item for item in ITEMS}
    lines = []
    for key in sorted(examples, key=int):
        if int(key) >= FRESH_FROM:
            raise SystemExit(f"example {key} is in the fresh held-out batch and may not be an example")
        if int(key) % 2 == 0 and not allow_even:
            raise SystemExit(f"example {key} is a held-out item; only odd-numbered items may be examples")
        mood, intensity, want, sarcastic = examples[key]
        reading = {"mood": mood, "intensity": intensity, "need": OWNER_WANT[want], "sarcastic": sarcastic == "yes"}
        lines.append("Message:\n" + framed_item(ns, by_id[key]) + "\nReading: " + json.dumps(reading))
    return (" Worked examples, labelled by this user himself; match his judgement on similar messages, but read"
            " each new message on its own merits:\n\n" + "\n\n".join(lines) + "\n\n")


class StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path, target=None):
        if name == "open_webui" or name.startswith("open_webui."):
            return importlib.machinery.ModuleSpec(name, self, is_package=True)
        return None

    def create_module(self, spec):
        module = types.ModuleType(spec.name)
        module.__path__ = []
        module.__getattr__ = lambda attr: type(attr, (), {})
        return module

    def exec_module(self, module):
        pass


def load_pilot():
    with sqlite3.connect(DB, uri=True) as db:
        src = db.execute('SELECT content FROM "function" WHERE id = ?', ("jarvis_personaforge_pilot",)).fetchone()[0]
    sys.meta_path.insert(0, StubFinder())
    ns = {"__name__": "jarvis_pilot_perception", "__file__": "/tmp/pilot.py"}
    exec(compile(src, "pilot", "exec"), ns)
    marks = re.findall(r"^# JARVIS Pilot (\S+)", src, re.M)
    return ns, marks[-1] if marks else None


def ask(system, text, schema, predict):
    body = {"model": MODEL, "think": False, "stream": False, "format": schema,
            "options": dict(OPTIONS, num_predict=predict),
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}]}
    req = Request(URL + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    started = time.monotonic()
    with build_opener(ProxyHandler({})).open(req, timeout=120) as r:
        content = json.loads(r.read())["message"]["content"]
    try:
        return json.loads(content), round((time.monotonic() - started) * 1000)
    except ValueError:
        return None, round((time.monotonic() - started) * 1000)


def candidate_schema(ns):
    return {"type": "object", "additionalProperties": False,
            "required": ["mood", "intensity", "need", "sarcastic", "confidence", "openness", "feedback"],
            "properties": {
                "mood": {"type": "string", "enum": list(ns["MOODS"])},
                "intensity": {"type": "string", "enum": ["low", "medium", "high"]},
                "need": {"type": "string", "enum": list(NEEDS)},
                "sarcastic": {"type": "boolean"},
                "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
                "openness": {"type": "string", "enum": ["closed", "neutral", "open"]},
                "feedback": {"type": "string", "enum": list(ns["FEEDBACK"])}}}


def main():
    ns, version = load_pilot()
    wanted = set(filter(None, os.environ.get("JARVIS_ARMS", "").split(",")))
    print("Perception", json.dumps({"patch": version, "model": MODEL, "items": len(ITEMS)}), flush=True)
    candidate = CANDIDATE_PROMPT + ns["FEEDBACK_RULES"]
    candidate2 = CANDIDATE2_PROMPT + ns["FEEDBACK_RULES"]
    examples = globals().get("EXAMPLES")
    allow_even = bool(globals().get("EXAMPLES_ALL"))
    odd = {key: value for key, value in (examples or {}).items() if int(key) % 2}
    candidate3 = CANDIDATE2_PROMPT + examples_block(ns, odd) + ns["FEEDBACK_RULES"] if odd else None
    candidate4 = (CANDIDATE2_PROMPT + examples_block(ns, examples, allow_even=True) + ns["FEEDBACK_RULES"]
                  if examples and allow_even else None)
    if examples:
        print("Examples", json.dumps({"count": len(examples), "odd": len(odd), "all": allow_even}), flush=True)
    for item in ITEMS:
        framed = framed_item(ns, item)
        if not wanted or "installed" in wanted:
            mood, mood_ms = ask(ns["MOOD_PROMPT"], framed, ns["MOOD_SCHEMA"], 128)
            intent, intent_ms = ask(ns["INTENT_PROMPT"], item["message"], ns["INTENT_SCHEMA"], 32)
            print("P " + json.dumps({"id": item["id"], "arm": "installed", "mood": mood, "intent": intent,
                                     "ms": {"mood": mood_ms, "intent": intent_ms}}), flush=True)
        if not wanted or "candidate" in wanted:
            reading, ms = ask(candidate, framed, candidate_schema(ns), 160)
            print("P " + json.dumps({"id": item["id"], "arm": "candidate", "mood": reading, "ms": {"mood": ms}}),
                  flush=True)
        if not wanted or "candidate2" in wanted:
            reading, ms = ask(candidate2, framed, candidate_schema(ns), 160)
            print("P " + json.dumps({"id": item["id"], "arm": "candidate2", "mood": reading, "ms": {"mood": ms}}),
                  flush=True)
        for arm, prompt in (("candidate3", candidate3), ("candidate4", candidate4)):
            if prompt and (not wanted or arm in wanted):
                reading, ms = ask(prompt, framed, candidate_schema(ns), 160)
                print("P " + json.dumps({"id": item["id"], "arm": arm, "mood": reading, "ms": {"mood": ms}}),
                      flush=True)


# Copied from benchmarks/perception_set.json; perception_score.py checks they still match.
ITEMS = json.loads(r'''[
 {
  "id": 1,
  "context": [],
  "message": "Morning JARVIS, how's it going?"
 },
 {
  "id": 2,
  "context": [],
  "message": "hey"
 },
 {
  "id": 3,
  "context": [],
  "message": "Evening. Anything I should know about before I start?"
 },
 {
  "id": 4,
  "context": [
   [
    "assistant",
    "Good evening, sir. All services are running."
   ]
  ],
  "message": "cool"
 },
 {
  "id": 5,
  "context": [],
  "message": "The NAS just dropped off the network again. Third time this week."
 },
 {
  "id": 6,
  "context": [],
  "message": "Oh fantastic, the NAS died again. Love that for me."
 },
 {
  "id": 7,
  "context": [],
  "message": "Why does Paperless keep failing to import scans?"
 },
 {
  "id": 8,
  "context": [],
  "message": "I swear if Home Assistant forgets my lights one more time I'm throwing the hub out the window."
 },
 {
  "id": 9,
  "context": [],
  "message": "Can you check whether the backup ran last night?"
 },
 {
  "id": 10,
  "context": [],
  "message": "Backup's done, finally. That took forever."
 },
 {
  "id": 11,
  "context": [],
  "message": "WE'RE BACK. The mount works!"
 },
 {
  "id": 12,
  "context": [
   [
    "user",
    "Trying the new mount options now."
   ],
   [
    "assistant",
    "Standing by, sir."
   ]
  ],
  "message": "It works."
 },
 {
  "id": 13,
  "context": [],
  "message": "Just found an amazing new deathcore band, going to be on repeat all week."
 },
 {
  "id": 14,
  "context": [],
  "message": "Got my Cities: Skylines mod to load without crashing for the first time."
 },
 {
  "id": 15,
  "context": [],
  "message": "Server room is making a weird clicking noise and the RAID light is orange."
 },
 {
  "id": 16,
  "context": [],
  "message": "I smell burning near the PC. What do I do?"
 },
 {
  "id": 17,
  "context": [],
  "message": "Need the SoulSync fix in the next ten minutes, friends are coming over."
 },
 {
  "id": 18,
  "context": [],
  "message": "No rush, but at some point can we look at why Navidrome scans are slow?"
 },
 {
  "id": 19,
  "context": [],
  "message": "Long day. Don't really want to talk about servers."
 },
 {
  "id": 20,
  "context": [],
  "message": "Not feeling great today."
 },
 {
  "id": 21,
  "context": [],
  "message": "I'm exhausted. Can you just tell me if anything is actually broken?"
 },
 {
  "id": 22,
  "context": [],
  "message": "Today was rough. My cat knocked my coffee onto the keyboard and then work was a mess."
 },
 {
  "id": 23,
  "context": [],
  "message": "My cat knocked my coffee onto the keyboard this morning."
 },
 {
  "id": 24,
  "context": [],
  "message": "My cat knocked my coffee onto the keyboard this morning, absolute legend of a cat."
 },
 {
  "id": 25,
  "context": [
   [
    "assistant",
    "One might say the printer has developed opinions, sir."
   ]
  ],
  "message": "sure."
 },
 {
  "id": 26,
  "context": [
   [
    "assistant",
    "One might say the printer has developed opinions, sir."
   ]
  ],
  "message": "ha, it definitely has"
 },
 {
  "id": 27,
  "context": [],
  "message": "Just answer the question."
 },
 {
  "id": 28,
  "context": [],
  "message": "ok"
 },
 {
  "id": 29,
  "context": [
   [
    "assistant",
    "I'd keep the old config until the new one passes a test, sir."
   ]
  ],
  "message": "fine, whatever"
 },
 {
  "id": 30,
  "context": [
   [
    "assistant",
    "I'd keep the old config until the new one passes a test, sir."
   ]
  ],
  "message": "Good call, I'll test it first."
 },
 {
  "id": 31,
  "context": [],
  "message": "Can you make it faster?"
 },
 {
  "id": 32,
  "context": [],
  "message": "Is it still doing the thing?"
 },
 {
  "id": 33,
  "context": [],
  "message": "What do you think about switching the reverse proxy to Caddy?"
 },
 {
  "id": 34,
  "context": [],
  "message": "Give me some ideas for a cool Home Assistant dashboard."
 },
 {
  "id": 35,
  "context": [],
  "message": "How does Honcho actually decide what to remember?"
 },
 {
  "id": 36,
  "context": [],
  "message": "Explain how SoulSync talks to slskd, I want to understand the whole chain."
 },
 {
  "id": 37,
  "context": [],
  "message": "What did we decide about the backup schedule last week?"
 },
 {
  "id": 38,
  "context": [],
  "message": "Do you remember what music I'm into?"
 },
 {
  "id": 39,
  "context": [],
  "message": "My sister is visiting next weekend."
 },
 {
  "id": 40,
  "context": [],
  "message": "I moved the NAS to the shelf under the desk."
 },
 {
  "id": 41,
  "context": [],
  "message": "Stop explaining your jokes."
 },
 {
  "id": 42,
  "context": [],
  "message": "That last answer was way too long."
 },
 {
  "id": 43,
  "context": [],
  "message": "That was actually a really good explanation, thanks."
 },
 {
  "id": 44,
  "context": [
   [
    "assistant",
    "The backup failed at 02:14, sir, and has not run since."
   ]
  ],
  "message": "Brilliant. Just brilliant."
 },
 {
  "id": 45,
  "context": [
   [
    "assistant",
    "The backup completed at 02:14, sir, all 312 GB."
   ]
  ],
  "message": "Brilliant."
 },
 {
  "id": 46,
  "context": [],
  "message": "Yeah sure, because rebooting it a fourth time will definitely fix it."
 },
 {
  "id": 47,
  "context": [],
  "message": "lol the printer jammed on a single page, peak technology"
 },
 {
  "id": 48,
  "context": [],
  "message": "Gaming for a bit, keep it quiet unless something's on fire."
 },
 {
  "id": 49,
  "context": [],
  "message": "I've been at this config for three hours and I'm about done."
 },
 {
  "id": 50,
  "context": [],
  "message": "I've been at this config for three hours and I think I finally get it."
 },
 {
  "id": 51,
  "context": [],
  "message": "Honestly I just want to vent for a second, the ISP was down all afternoon."
 },
 {
  "id": 52,
  "context": [],
  "message": "The ISP was down all afternoon, anything I can do so it doesn't take Home Assistant offline next time?"
 },
 {
  "id": 53,
  "context": [],
  "message": "Big presentation tomorrow and the laptop won't connect to the projector."
 },
 {
  "id": 54,
  "context": [],
  "message": "Can't sleep. Thought I'd tinker with the homelab."
 },
 {
  "id": 55,
  "context": [],
  "message": "You're getting pretty good at this."
 },
 {
  "id": 56,
  "context": [],
  "message": "Why would you say that?"
 },
 {
  "id": 57,
  "context": [],
  "message": "Bet you can't name three deathcore bands."
 },
 {
  "id": 58,
  "context": [],
  "message": "Quick one: what port does Proxmox use?"
 },
 {
  "id": 59,
  "context": [],
  "message": "ugh"
 },
 {
  "id": 60,
  "context": [],
  "message": "Thanks JARVIS, that's all for tonight."
 },
 {
  "id": 61,
  "context": [],
  "message": "Night JARVIS."
 },
 {
  "id": 62,
  "context": [],
  "message": "Cheers, that sorted it."
 },
 {
  "id": 63,
  "context": [],
  "message": "Back from work. What's new?"
 },
 {
  "id": 64,
  "context": [],
  "message": "The Plex transcoder crashed mid-movie. Classic."
 },
 {
  "id": 65,
  "context": [],
  "message": "Plex crashed mid-movie for the third night running and I'm sick of it."
 },
 {
  "id": 66,
  "context": [
   [
    "assistant",
    "The update is installed, sir, and the service restarted cleanly."
   ]
  ],
  "message": "Great."
 },
 {
  "id": 67,
  "context": [
   [
    "assistant",
    "The update failed and rolled back, sir."
   ]
  ],
  "message": "Great."
 },
 {
  "id": 68,
  "context": [],
  "message": "I upgraded the server to 64 GB of RAM."
 },
 {
  "id": 69,
  "context": [],
  "message": "Heads up, the power company is doing maintenance Saturday morning."
 },
 {
  "id": 70,
  "context": [
   [
    "assistant",
    "The backup completed at 02:14, sir."
   ]
  ],
  "message": "No, I meant the other backup, the one on the NAS."
 },
 {
  "id": 71,
  "context": [
   [
    "assistant",
    "Navidrome supports several transcoding formats, sir, including Opus and MP3."
   ]
  ],
  "message": "That's not what I asked."
 },
 {
  "id": 72,
  "context": [],
  "message": "You said the backup finished but it's still running."
 },
 {
  "id": 73,
  "context": [],
  "message": "What time is it in Tokyo?"
 },
 {
  "id": 74,
  "context": [],
  "message": "Is Honcho up?"
 },
 {
  "id": 75,
  "context": [],
  "message": "Remind me what port Navidrome is on?"
 },
 {
  "id": 76,
  "context": [],
  "message": "Rough week. Can you help me figure out why the Pi keeps rebooting?"
 },
 {
  "id": 77,
  "context": [],
  "message": "Rough week honestly. Just needed to say that."
 },
 {
  "id": 78,
  "context": [],
  "message": "meh"
 },
 {
  "id": 79,
  "context": [],
  "message": "Finally beat that boss I've been stuck on for days!"
 },
 {
  "id": 80,
  "context": [],
  "message": "Just finished the new interchange in Cities: Skylines and traffic actually flows."
 },
 {
  "id": 81,
  "context": [],
  "message": "That new deathcore album dropped today, absolutely crushing."
 },
 {
  "id": 82,
  "context": [],
  "message": "lol Home Assistant just turned every light in the house purple for no reason"
 },
 {
  "id": 83,
  "context": [],
  "message": "The basement is flooding and the UPS is sitting on the floor."
 },
 {
  "id": 84,
  "context": [],
  "message": "Can't log into Proxmox at all, the web UI won't load."
 },
 {
  "id": 85,
  "context": [],
  "message": "Whenever you get a sec, can you clean up the old Docker images?"
 },
 {
  "id": 86,
  "context": [
   [
    "assistant",
    "Shall I restart the container, sir?"
   ]
  ],
  "message": "Sure, go ahead."
 },
 {
  "id": 87,
  "context": [
   [
    "assistant",
    "Shall I restart the container now, sir?"
   ]
  ],
  "message": "Nah, leave it."
 },
 {
  "id": 88,
  "context": [],
  "message": "Stop calling everything 'splendid'."
 },
 {
  "id": 89,
  "context": [
   [
    "assistant",
    "The router appears to have taken the evening off, sir. Union rules, I expect."
   ]
  ],
  "message": "Ha, nice one."
 },
 {
  "id": 90,
  "context": [
   [
    "assistant",
    "The router appears to have taken the evening off, sir. Union rules, I expect."
   ]
  ],
  "message": "Not now."
 },
 {
  "id": 91,
  "context": [],
  "message": "What's your favourite deathcore band?"
 },
 {
  "id": 92,
  "context": [],
  "message": "Bet you can't get the backup to finish faster than last night."
 },
 {
  "id": 93,
  "context": [],
  "message": "Heading to bed, keep an eye on the transfer."
 },
 {
  "id": 94,
  "context": [],
  "message": "Thanks, that's exactly what I needed."
 },
 {
  "id": 95,
  "context": [],
  "message": "Took me all evening but the VPN finally works."
 },
 {
  "id": 96,
  "context": [],
  "message": "Took me all evening and the VPN still doesn't work."
 },
 {
  "id": 97,
  "context": [],
  "message": "Oh good, another Windows update that broke audio. Just what I wanted."
 },
 {
  "id": 98,
  "context": [],
  "message": "Can you explain what a reverse proxy actually does? Keep it short."
 },
 {
  "id": 99,
  "context": [],
  "message": "Why is the fan so loud right now?"
 },
 {
  "id": 100,
  "context": [],
  "message": "Good morning! Big day today, finally migrating the media server."
 }
]''')

if __name__ == "__main__":
    main()
