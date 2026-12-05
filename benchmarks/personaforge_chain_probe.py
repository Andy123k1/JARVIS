"""Sample full regeneration chains for the calendar remark, as the installed Pilot would.

Read-only: takes definitions from the installed Pilot source and calls Ollama directly.
Each chain is a first reply plus two regenerations, each seeing earlier openings.
Compares the installed casual cue with a revised one. Prints replies and scores only.
"""
import ast, json, os, re, sqlite3
from difflib import SequenceMatcher
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
CHAINS = int(os.environ.get("JARVIS_CHAINS", "4"))
Q = "My calendar just booked a meeting to discuss why I have too many meetings."
NAMES = {"COMPACT_DELIVERY", "REGENERATION_APPROACHES", "ROLE",
         "regeneration_guidance", "compact_personality"}
REVISED = (
    "For a playful remark, react with one dry observation that adds"
    " something new: an implication, a consequence or a wry comparison."
    " Do not restate or paraphrase the remark."
    " For an ordinary social remark, respond naturally."
    " Use one or two short sentences. End on the observation itself:"
    " no offers of help, questions or suggestions unless the user asked"
    " for them. A playful remark needs no tool.")
RESTATE = re.compile(r"meeting to (discuss|address)|too many meetings"
                     r"|the very (issue|thing|problem)", re.I)
OFFER = re.compile(r"\?|\b(shall i|should i|would you like|i can"
                   r"|i could|want me to|shall we)\b", re.I)


def installed():
    with sqlite3.connect(DB, uri=True) as db:
        src = db.execute('SELECT content FROM "function" WHERE id = ?',
                         ("jarvis_personaforge_pilot",)).fetchone()[0]
        params = json.loads(db.execute(
            "SELECT params FROM model WHERE id = ?",
            ("jarvis-personaforge-pilot",)).fetchone()[0])
    keep = {}
    for node in ast.parse(src).body:
        name = getattr(node, "name", None)
        if isinstance(node, ast.Assign):
            name = getattr(node.targets[0], "id", None)
        if name in NAMES:
            keep[name] = node
    if NAMES - keep.keys():
        raise SystemExit(f"Missing: {sorted(NAMES - keep.keys())}")
    ns = {"json": json}
    exec(compile(ast.Module(list(keep.values()), []), "pilot", "exec"), ns)
    return ns, params, "# JARVIS Pilot 0.1.5" in src


def chat(system, params):
    opts = {k: params[k] for k in ("temperature", "num_ctx", "top_p",
                                   "top_k", "min_p", "seed") if k in params}
    body = {"model": "qwen3:14b", "think": False, "stream": False,
            "options": opts, "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": Q}]}
    req = Request(URL + "/api/chat", json.dumps(body).encode(),
                  {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=120) as r:
        return json.loads(r.read())["message"]["content"].strip()


def main():
    live, params, is_015 = installed()
    persona = live["compact_personality"](live["ROLE"])
    cues = {"installed": live["COMPACT_DELIVERY"]["casual"],
            "revised": REVISED}
    print("Pilot", json.dumps({"pilot_015": is_015, "chains": CHAINS}))
    summary = {}
    for arm, cue in cues.items():
        sims, restated, offers, openings = [], 0, 0, []
        for c in range(1, CHAINS + 1):
            replies = []
            for branch in range(3):
                parts = [params.get("system") or "", persona + "\n\n" + cue]
                if replies:
                    parts.append(live["regeneration_guidance"](
                        tuple(reversed(replies)), branch=branch))
                reply = chat("\n".join(parts), params)
                replies.append(reply)
                print(f"{arm} chain {c}.{branch + 1} | {reply}")
            pairs = [(a, b) for i, a in enumerate(replies)
                     for b in replies[i + 1:]]
            sims.append(max(SequenceMatcher(None, a.lower(), b.lower())
                            .ratio() for a, b in pairs))
            restated += sum(bool(RESTATE.search(r)) for r in replies)
            offers += sum(bool(OFFER.search(r)) for r in replies)
            openings.append(len({" ".join(r.lower().split()[:3])
                                 for r in replies}))
        n = CHAINS * 3
        summary[arm] = {
            "replies": n,
            "max_similarity_per_chain": [round(s, 2) for s in sims],
            "restated_remark": restated, "offers_or_questions": offers,
            "distinct_openings_per_chain": openings}
    print("Summary", json.dumps(summary))


main()
