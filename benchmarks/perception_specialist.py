"""CPU specialist classifiers on the fictional perception set: an M2 comparison against the Qwen readers.

Runs in a throwaway container (see benchmarks/results/perception_m2.md for the command); no Open WebUI,
Ollama or Honcho access. Three small Hugging Face models, CPU only:

  j-hartmann/emotion-english-distilroberta-base   seven Ekman emotions
  SamLowe/roberta-base-go_emotions                28 GoEmotions labels (includes amusement and annoyance)
  cardiffnlp/twitter-roberta-base-irony           irony, used as the sarcasm flag for both arms

Each emotion model is run on the latest message alone and on the earlier turns plus the message. Labels
are mapped onto JARVIS's moods with fixed tables written before scoring (no model has "curt", and only
GoEmotions has a counterpart for "playful"). Confidence is high when the top label's score is at least
0.8. The output lines use perception_eval.py's format and are scored with perception_score.py; the owner's
labels are not used here.
"""
import json, sys, time

from transformers import pipeline

EKMAN = {"anger": "frustrated", "disgust": "frustrated", "fear": "stressed", "joy": "upbeat",
         "neutral": "neutral", "sadness": "low", "surprise": "upbeat"}
GO = {**{k: "upbeat" for k in ("admiration", "approval", "gratitude", "joy", "excitement", "love", "optimism",
                               "pride", "relief", "caring", "desire")},
      "amusement": "playful",
      **{k: "frustrated" for k in ("anger", "annoyance", "disapproval", "disgust")},
      **{k: "stressed" for k in ("fear", "nervousness")},
      **{k: "low" for k in ("sadness", "disappointment", "grief", "remorse", "embarrassment")},
      **{k: "neutral" for k in ("confusion", "curiosity", "realization", "surprise", "neutral")}}
MODELS = {"ekman": ("j-hartmann/emotion-english-distilroberta-base", EKMAN),
          "goemo": ("SamLowe/roberta-base-go_emotions", GO)}


def texts(item):
    earlier = " ".join(text for _, text in item["context"])
    return {"msg": item["message"], "ctx": (earlier + " " + item["message"]).strip()}


def top(classifier, text):
    started = time.monotonic()
    scores = classifier(text, top_k=None, truncation=True)
    if scores and isinstance(scores[0], list):
        scores = scores[0]
    best = max(scores, key=lambda s: s["score"])
    return best, round((time.monotonic() - started) * 1000)


def main():
    irony = pipeline("text-classification", model="cardiffnlp/twitter-roberta-base-irony", device=-1)
    loaded = {name: (pipeline("text-classification", model=model, device=-1), table)
              for name, (model, table) in MODELS.items()}
    print("Specialist", json.dumps({"items": len(ITEMS), "models": [m for m, _ in MODELS.values()]}), flush=True)
    for item in ITEMS:
        variants = texts(item)
        sarcasm = {}
        for kind, text in variants.items():
            best, ms = top(irony, text)
            sarcasm[kind] = (best["label"].lower() in ("irony", "label_1"), ms)
        for name, (classifier, table) in loaded.items():
            for kind, text in variants.items():
                best, ms = top(classifier, text)
                reading = {"mood": table.get(best["label"].lower(), "other"), "label": best["label"], "score": round(best["score"], 3),
                           "confidence": "high" if best["score"] >= 0.8 else "low", "sarcastic": sarcasm[kind][0]}
                print("P " + json.dumps({"id": item["id"], "arm": f"{name}_{kind}", "mood": reading,
                                         "ms": {"mood": ms, "irony": sarcasm[kind][1]}}), flush=True)


# Copied from benchmarks/perception_set.json.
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
 }
]''')

if __name__ == "__main__":
    main()
