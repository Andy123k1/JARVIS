"""Show the Honcho evidence the installed Pilot would give JARVIS for one question.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed, runs its
own Honcho recall for the question as if it were the first message of a new
chat, then applies its evidence selection. Prints the recall categories and
the evidence block. Honcho reads only; nothing is written or sent to the model.
Set JARVIS_QUERY to test another question. Use it with fictional test data.
"""
import asyncio, importlib.abc, importlib.machinery, json, os, sqlite3, sys
import types, uuid

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
DATA = os.environ.get("JARVIS_DATA", "/app/backend/data")
QUERY = os.environ.get("JARVIS_QUERY",
                       "What exactly did I say about my soldering iron?")
PILOT = "jarvis-personaforge-pilot"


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
    sys.meta_path.insert(0, StubFinder())
    ns = {"__name__": "jarvis_pilot_probe", "__file__": "/tmp/pilot.py"}
    exec(compile(src, "pilot", "exec"), ns)
    return ns


async def main():
    ns = load_pilot()
    owner = json.loads(open(f"{DATA}/.jarvis-honcho.json").read())["owner_id"]

    class Chats:
        @staticmethod
        async def get_chat_by_id(chat_id):
            return types.SimpleNamespace(user_id=owner, meta={})

        @staticmethod
        async def get_message_by_id_and_message_id(chat_id, message_id):
            return {"role": "user", "content": QUERY}

    honcho = ns["HonchoMemory"]()
    recall = honcho.recall_context
    for function in (recall, recall.__globals__.get("_scope")):
        if function is not None:
            function.__globals__["Chats"] = Chats
    user = {"id": owner, "role": "admin"}
    metadata = {"model_id": PILOT, "chat_id": str(uuid.uuid4()),
                "user_message_id": str(uuid.uuid4())}
    memory, assistant = await recall(user, metadata, {"id": PILOT}, model_id=PILOT)
    print("Query", json.dumps({"query": QUERY, "assistant_recall": assistant}))
    if memory is None:
        print("Recall returned nothing (out of scope).")
        return
    for key, rows in memory.items():
        rows = rows if isinstance(rows, list) else [rows]
        print(f"Recall|{key}|{len(rows)}")
        for row in rows:
            text = row.get("text") if isinstance(row, dict) else None
            speaker = row.get("speaker") or row.get("subject") if isinstance(
                row, dict) else None
            print("   ", json.dumps({"speaker": speaker,
                                     "text": (text or str(row))[:140]},
                                    ensure_ascii=False))
    evidence = ns["select_evidence"](memory, exact_quote=assistant)
    print("Evidence", ns["format_evidence"](evidence))


asyncio.run(main())
