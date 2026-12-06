"""Regeneration chains on the Pilot's ordinary path: an open-ended and a factual request.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed, builds the
ordinary prompt (profile, checkpoint and closing rules) with a fictional memory
line, then samples a first reply and two regenerations per chain. Compares the
installed guidance with the candidate guidance, which also lists the leading
sentence of longer earlier replies, conditional on the request being open-ended.
The factual request checks that regenerations keep the same facts.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, types
from difflib import SequenceMatcher
from itertools import combinations
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
CHAINS = int(os.environ.get("JARVIS_CHAINS", "4"))
PROMPTS = {
    "ideas": "Give me an idea for something fun to build this weekend.",
    "raid": "What does RAID 1 do, and how many disks does it need at minimum?",
}
MEMORY = ("Relevant memory (fictional test record): the user is designing a"
          " futuristic desktop interface. Source: user message.")
STOP = set("a an the to for of and or with your you it its that this is be"
           " i suggest recommend propose building build design designing"
           " creating create crafting simple small".split())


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
        src = db.execute('SELECT content FROM "function" WHERE id = ?',
                         ("jarvis_personaforge_pilot",)).fetchone()[0]
        params = json.loads(db.execute(
            "SELECT params FROM model WHERE id = ?",
            ("jarvis-personaforge-pilot",)).fetchone()[0])
    sys.meta_path.insert(0, StubFinder())
    ns = {"__name__": "jarvis_pilot_probe", "__file__": "/tmp/pilot.py"}
    exec(compile(src, "pilot", "exec"), ns)
    version = re.search(r"^version:\s*(\S+)", src, re.M)
    return ns, params, ns["Filter"]().personality, version[1] if version else None


def chat(system, options, prompt):
    body = {"model": "qwen3:14b", "think": False, "stream": False,
            "options": options, "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt}]}
    req = Request(URL + "/api/chat", json.dumps(body).encode(),
                  {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=120) as r:
        return json.loads(r.read())["message"]["content"].strip()


def first_sentence(text):
    sentence = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0]
    return sentence[:160]


def candidate_points(previous):
    """The candidate's extra guidance line (mirrors personaforge_bridge)."""
    points = []
    for reply in previous:
        if len(re.findall(r"[.!?](?:\s|$)", reply.strip())) >= 3:
            point = first_sentence(reply)
            if point and point not in points:
                points.append(point)
    if not points:
        return ""
    items = ", ".join(json.dumps(p, ensure_ascii=False) for p in points)
    return ("Earlier replies to this request led with " + items + ". If the request"
            " is open-ended, choose a clearly different idea or angle; if it has a"
            " single correct answer, keep the same facts and change only the"
            " wording.")


def raid_correct(text):
    low = text.lower()
    return "mirror" in low and bool(re.search(r"\b(two|2)\b", low))


def idea_words(text):
    words = re.findall(r"[a-z]+", first_sentence(text).lower())
    return {w for w in words if w not in STOP and len(w) > 2}


def main():
    ns, params, personality, version = load_pilot()
    options = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    closing = ns.get("ORDINARY_CLOSING", "")
    base = "\n".join([params.get("system") or "", personality + "\n\n" + MEMORY,
                      ns["PROJECT_CHECKPOINTS"] + ("\n" + closing if closing else "")])
    print("Pilot", json.dumps({"version": version, "chains": CHAINS,
                               "closing_rule": bool(closing)}))
    summary = {}
    for name, prompt in PROMPTS.items():
        for arm in ("installed", "candidate"):
            overlaps, sims, questions, correct = [], [], 0, 0
            for c in range(1, CHAINS + 1):
                replies = []
                for branch in range(3):
                    parts = [base]
                    if replies:
                        previous = tuple(reversed(replies))
                        parts.append(ns["regeneration_guidance"](previous,
                                                                 branch=branch))
                        if arm == "candidate":
                            parts.append(candidate_points(previous))
                    reply = chat("\n".join(p for p in parts if p), options, prompt)
                    replies.append(reply)
                    questions += reply.rstrip().endswith("?")
                    correct += raid_correct(reply)
                    print(f"R|{name}|{arm}|{c}.{branch + 1}| {reply}")
                for a, b in combinations(replies, 2):
                    wa, wb = idea_words(a), idea_words(b)
                    overlaps.append(len(wa & wb) / max(1, len(wa | wb)))
                    sims.append(SequenceMatcher(None, a.lower(), b.lower()).ratio())
            row = {"replies": CHAINS * 3,
                   "idea_word_overlap_mean": round(sum(overlaps) / len(overlaps), 2),
                   "idea_word_overlap_max": round(max(overlaps), 2),
                   "text_similarity_mean": round(sum(sims) / len(sims), 2),
                   "ending_questions": questions}
            if name == "raid":
                row["facts_kept"] = correct
            summary[f"{name}/{arm}"] = row
    print("Summary", json.dumps(summary))

main()
