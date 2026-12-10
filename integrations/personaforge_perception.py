"""The Pilot's perception reader: the owner's own labelled examples beside a measured reading prompt.

Measured in M2 (benchmarks/results/perception_m2.md) as candidate4: on 40 fresh messages it read mood 82%, what the
owner wants 72% (85% in four groups), intensity 88%, with one confident mistake, against the old mood call's 75% and
five. The owner's labels are private: they never enter the repository and reach the Pilot only through its
`perception_examples` setting (a JSON object of item number to [mood, intensity, want, sarcastic]). The fictional
messages they label are public and kept here. Without valid examples the Pilot keeps the earlier mood call.
"""

import json

# Worded only from the first run's tuning-half misses (perception_eval.py candidate2).
READER_PROMPT = (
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
NEEDS = ("answer", "advice", "action", "support", "space", "banter", "heard")
INTENSITIES = ("low", "medium", "high")
READER_MOODS = ("neutral", "upbeat", "playful", "curt", "frustrated", "stressed", "low")
_READER = {"key": None, "prompt": None, "count": 0, "skipped": 0, "timeout": 2.5}

# Copied from benchmarks/perception_set.json: the fictional messages the owner labelled (no labels here).
READER_ITEMS = [{'id': 1, 'context': [], 'message': "Morning JARVIS, how's it going?"},
 {'id': 2, 'context': [], 'message': 'hey'},
 {'id': 3, 'context': [], 'message': 'Evening. Anything I should know about before I start?'},
 {'id': 4, 'context': [('assistant', 'Good evening, sir. All services are running.')], 'message': 'cool'},
 {'id': 5, 'context': [], 'message': 'The NAS just dropped off the network again. Third time this week.'},
 {'id': 6, 'context': [], 'message': 'Oh fantastic, the NAS died again. Love that for me.'},
 {'id': 7, 'context': [], 'message': 'Why does Paperless keep failing to import scans?'},
 {'id': 8,
  'context': [],
  'message': "I swear if Home Assistant forgets my lights one more time I'm throwing the hub out the window."},
 {'id': 9, 'context': [], 'message': 'Can you check whether the backup ran last night?'},
 {'id': 10, 'context': [], 'message': "Backup's done, finally. That took forever."},
 {'id': 11, 'context': [], 'message': "WE'RE BACK. The mount works!"},
 {'id': 12,
  'context': [('user', 'Trying the new mount options now.'), ('assistant', 'Standing by, sir.')],
  'message': 'It works.'},
 {'id': 13, 'context': [], 'message': 'Just found an amazing new deathcore band, going to be on repeat all week.'},
 {'id': 14, 'context': [], 'message': 'Got my Cities: Skylines mod to load without crashing for the first time.'},
 {'id': 15, 'context': [], 'message': 'Server room is making a weird clicking noise and the RAID light is orange.'},
 {'id': 16, 'context': [], 'message': 'I smell burning near the PC. What do I do?'},
 {'id': 17, 'context': [], 'message': 'Need the SoulSync fix in the next ten minutes, friends are coming over.'},
 {'id': 18, 'context': [], 'message': 'No rush, but at some point can we look at why Navidrome scans are slow?'},
 {'id': 19, 'context': [], 'message': "Long day. Don't really want to talk about servers."},
 {'id': 20, 'context': [], 'message': 'Not feeling great today.'},
 {'id': 21, 'context': [], 'message': "I'm exhausted. Can you just tell me if anything is actually broken?"},
 {'id': 22,
  'context': [],
  'message': 'Today was rough. My cat knocked my coffee onto the keyboard and then work was a mess.'},
 {'id': 23, 'context': [], 'message': 'My cat knocked my coffee onto the keyboard this morning.'},
 {'id': 24,
  'context': [],
  'message': 'My cat knocked my coffee onto the keyboard this morning, absolute legend of a cat.'},
 {'id': 25, 'context': [('assistant', 'One might say the printer has developed opinions, sir.')], 'message': 'sure.'},
 {'id': 26,
  'context': [('assistant', 'One might say the printer has developed opinions, sir.')],
  'message': 'ha, it definitely has'},
 {'id': 27, 'context': [], 'message': 'Just answer the question.'},
 {'id': 28, 'context': [], 'message': 'ok'},
 {'id': 29,
  'context': [('assistant', "I'd keep the old config until the new one passes a test, sir.")],
  'message': 'fine, whatever'},
 {'id': 30,
  'context': [('assistant', "I'd keep the old config until the new one passes a test, sir.")],
  'message': "Good call, I'll test it first."},
 {'id': 31, 'context': [], 'message': 'Can you make it faster?'},
 {'id': 32, 'context': [], 'message': 'Is it still doing the thing?'},
 {'id': 33, 'context': [], 'message': 'What do you think about switching the reverse proxy to Caddy?'},
 {'id': 34, 'context': [], 'message': 'Give me some ideas for a cool Home Assistant dashboard.'},
 {'id': 35, 'context': [], 'message': 'How does Honcho actually decide what to remember?'},
 {'id': 36, 'context': [], 'message': 'Explain how SoulSync talks to slskd, I want to understand the whole chain.'},
 {'id': 37, 'context': [], 'message': 'What did we decide about the backup schedule last week?'},
 {'id': 38, 'context': [], 'message': "Do you remember what music I'm into?"},
 {'id': 39, 'context': [], 'message': 'My sister is visiting next weekend.'},
 {'id': 40, 'context': [], 'message': 'I moved the NAS to the shelf under the desk.'},
 {'id': 41, 'context': [], 'message': 'Stop explaining your jokes.'},
 {'id': 42, 'context': [], 'message': 'That last answer was way too long.'},
 {'id': 43, 'context': [], 'message': 'That was actually a really good explanation, thanks.'},
 {'id': 44,
  'context': [('assistant', 'The backup failed at 02:14, sir, and has not run since.')],
  'message': 'Brilliant. Just brilliant.'},
 {'id': 45, 'context': [('assistant', 'The backup completed at 02:14, sir, all 312 GB.')], 'message': 'Brilliant.'},
 {'id': 46, 'context': [], 'message': 'Yeah sure, because rebooting it a fourth time will definitely fix it.'},
 {'id': 47, 'context': [], 'message': 'lol the printer jammed on a single page, peak technology'},
 {'id': 48, 'context': [], 'message': "Gaming for a bit, keep it quiet unless something's on fire."},
 {'id': 49, 'context': [], 'message': "I've been at this config for three hours and I'm about done."},
 {'id': 50, 'context': [], 'message': "I've been at this config for three hours and I think I finally get it."},
 {'id': 51, 'context': [], 'message': 'Honestly I just want to vent for a second, the ISP was down all afternoon.'},
 {'id': 52,
  'context': [],
  'message': "The ISP was down all afternoon, anything I can do so it doesn't take Home Assistant offline next "
             'time?'},
 {'id': 53, 'context': [], 'message': "Big presentation tomorrow and the laptop won't connect to the projector."},
 {'id': 54, 'context': [], 'message': "Can't sleep. Thought I'd tinker with the homelab."},
 {'id': 55, 'context': [], 'message': "You're getting pretty good at this."},
 {'id': 56, 'context': [], 'message': 'Why would you say that?'},
 {'id': 57, 'context': [], 'message': "Bet you can't name three deathcore bands."},
 {'id': 58, 'context': [], 'message': 'Quick one: what port does Proxmox use?'},
 {'id': 59, 'context': [], 'message': 'ugh'},
 {'id': 60, 'context': [], 'message': "Thanks JARVIS, that's all for tonight."},
 {'id': 61, 'context': [], 'message': 'Night JARVIS.'},
 {'id': 62, 'context': [], 'message': 'Cheers, that sorted it.'},
 {'id': 63, 'context': [], 'message': "Back from work. What's new?"},
 {'id': 64, 'context': [], 'message': 'The Plex transcoder crashed mid-movie. Classic.'},
 {'id': 65, 'context': [], 'message': "Plex crashed mid-movie for the third night running and I'm sick of it."},
 {'id': 66,
  'context': [('assistant', 'The update is installed, sir, and the service restarted cleanly.')],
  'message': 'Great.'},
 {'id': 67, 'context': [('assistant', 'The update failed and rolled back, sir.')], 'message': 'Great.'},
 {'id': 68, 'context': [], 'message': 'I upgraded the server to 64 GB of RAM.'},
 {'id': 69, 'context': [], 'message': 'Heads up, the power company is doing maintenance Saturday morning.'},
 {'id': 70,
  'context': [('assistant', 'The backup completed at 02:14, sir.')],
  'message': 'No, I meant the other backup, the one on the NAS.'},
 {'id': 71,
  'context': [('assistant', 'Navidrome supports several transcoding formats, sir, including Opus and MP3.')],
  'message': "That's not what I asked."},
 {'id': 72, 'context': [], 'message': "You said the backup finished but it's still running."},
 {'id': 73, 'context': [], 'message': 'What time is it in Tokyo?'},
 {'id': 74, 'context': [], 'message': 'Is Honcho up?'},
 {'id': 75, 'context': [], 'message': 'Remind me what port Navidrome is on?'},
 {'id': 76, 'context': [], 'message': 'Rough week. Can you help me figure out why the Pi keeps rebooting?'},
 {'id': 77, 'context': [], 'message': 'Rough week honestly. Just needed to say that.'},
 {'id': 78, 'context': [], 'message': 'meh'},
 {'id': 79, 'context': [], 'message': "Finally beat that boss I've been stuck on for days!"},
 {'id': 80,
  'context': [],
  'message': 'Just finished the new interchange in Cities: Skylines and traffic actually flows.'},
 {'id': 81, 'context': [], 'message': 'That new deathcore album dropped today, absolutely crushing.'},
 {'id': 82, 'context': [], 'message': 'lol Home Assistant just turned every light in the house purple for no reason'},
 {'id': 83, 'context': [], 'message': 'The basement is flooding and the UPS is sitting on the floor.'},
 {'id': 84, 'context': [], 'message': "Can't log into Proxmox at all, the web UI won't load."},
 {'id': 85, 'context': [], 'message': 'Whenever you get a sec, can you clean up the old Docker images?'},
 {'id': 86, 'context': [('assistant', 'Shall I restart the container, sir?')], 'message': 'Sure, go ahead.'},
 {'id': 87, 'context': [('assistant', 'Shall I restart the container now, sir?')], 'message': 'Nah, leave it.'},
 {'id': 88, 'context': [], 'message': "Stop calling everything 'splendid'."},
 {'id': 89,
  'context': [('assistant', 'The router appears to have taken the evening off, sir. Union rules, I expect.')],
  'message': 'Ha, nice one.'},
 {'id': 90,
  'context': [('assistant', 'The router appears to have taken the evening off, sir. Union rules, I expect.')],
  'message': 'Not now.'},
 {'id': 91, 'context': [], 'message': "What's your favourite deathcore band?"},
 {'id': 92, 'context': [], 'message': "Bet you can't get the backup to finish faster than last night."},
 {'id': 93, 'context': [], 'message': 'Heading to bed, keep an eye on the transfer.'},
 {'id': 94, 'context': [], 'message': "Thanks, that's exactly what I needed."},
 {'id': 95, 'context': [], 'message': 'Took me all evening but the VPN finally works.'},
 {'id': 96, 'context': [], 'message': "Took me all evening and the VPN still doesn't work."},
 {'id': 97, 'context': [], 'message': 'Oh good, another Windows update that broke audio. Just what I wanted.'},
 {'id': 98, 'context': [], 'message': 'Can you explain what a reverse proxy actually does? Keep it short.'},
 {'id': 99, 'context': [], 'message': 'Why is the fan so loud right now?'},
 {'id': 100, 'context': [], 'message': 'Good morning! Big day today, finally migrating the media server.'}]


def reader_schema(moods, feedback):
    return {"type": "object", "additionalProperties": False,
            "required": ["mood", "intensity", "need", "sarcastic", "confidence", "openness", "feedback"],
            "properties": {
                "mood": {"type": "string", "enum": list(moods)},
                "intensity": {"type": "string", "enum": list(INTENSITIES)},
                "need": {"type": "string", "enum": list(NEEDS)},
                "sarcastic": {"type": "boolean"},
                "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
                "openness": {"type": "string", "enum": ["closed", "neutral", "open"]},
                "feedback": {"type": "string", "enum": list(feedback)}}}


def parse_examples(text, limit=100):
    """The owner's labels from the setting: valid entries in item order, up to limit. Returns (examples, skipped)."""
    if not isinstance(text, str) or not text.strip():
        return {}, 0
    try:
        raw = json.loads(text)
    except ValueError:
        return {}, -1
    if not isinstance(raw, dict):
        return {}, -1
    known = {str(item["id"]) for item in READER_ITEMS}
    examples, skipped = {}, 0
    for key in sorted(raw, key=lambda k: int(k) if str(k).isdigit() else 10 ** 9):
        value = raw[key]
        if (str(key) in known and isinstance(value, list) and len(value) == 4 and value[0] in READER_MOODS
                and value[1] in INTENSITIES and value[2] in OWNER_WANT and value[3] in ("yes", "no")):
            examples[str(key)] = value
        else:
            skipped += 1
    limit = max(0, int(limit or 0))
    return dict(list(examples.items())[:limit]), skipped


def examples_block(frame, examples):
    """Worded exactly as measured (perception_eval.py examples_block)."""
    by_id = {str(item["id"]): item for item in READER_ITEMS}
    lines = []
    for key in sorted(examples, key=int):
        mood, intensity, want, sarcastic = examples[key]
        item = by_id[key]
        messages = [{"role": role, "content": text} for role, text in item["context"]]
        messages.append({"role": "user", "content": item["message"]})
        reading = {"mood": mood, "intensity": intensity, "need": OWNER_WANT[want], "sarcastic": sarcastic == "yes"}
        lines.append("Message:\n" + (frame(messages) or item["message"]) + "\nReading: " + json.dumps(reading))
    return (" Worked examples, labelled by this user himself; match his judgement on similar messages, but read"
            " each new message on its own merits:\n\n" + "\n\n".join(lines) + "\n\n")


def set_reader(text, limit, frame, feedback_rules, timeout=None):
    """Build the reader prompt from the setting once per change. No valid examples leaves the earlier mood call.

    The timeout (seconds, kept within 1-8) bounds each reading; warm readings take about 1.3-1.7 s, and the first
    message after the model has been unloaded needs longer.
    """
    if timeout is not None:  # None leaves the current limit, so an older caller cannot reset it.
        try:
            _READER["timeout"] = min(8.0, max(1.0, float(timeout)))
        except (TypeError, ValueError):
            _READER["timeout"] = 2.5
    key = (text, limit)
    if _READER["key"] == key:
        return _READER
    examples, skipped = parse_examples(text, limit)
    prompt = READER_PROMPT + examples_block(frame, examples) + feedback_rules if examples else None
    _READER.update(key=key, prompt=prompt, count=len(examples), skipped=skipped)
    return _READER
