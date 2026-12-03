"""Serve verified procedures through ReMe's keyword index and a read-only health check."""

import asyncio
import hmac
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException as APIError
from reme.components.keyword_index import BM25Index


@asynccontextmanager
async def lifespan(app: FastAPI):
    token = os.environ["JARVIS_REME_TOKEN"]
    if len(token) != 64 or any(char not in "0123456789abcdef" for char in token):
        raise ValueError("Expected a 32-byte ReMe lookup token in hex.")
    app.state.token = f"Bearer {token}".encode()
    app.state.procedures = {path.stem: path.read_text(encoding="utf-8").strip()
                            for path in Path("/procedures").glob("*.md")}
    if not app.state.procedures or any(not text or len(text) > 4000 for text in app.state.procedures.values()):
        raise ValueError("Expected verified procedure files with 1–4000 characters each.")
    index = BM25Index(name="jarvis-procedures")
    await index.start()
    try:
        await index.clear()
        await index.add_docs(app.state.procedures)
        app.state.index = index
        yield
    finally:
        await index.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def honcho_health():
    connection = HTTPConnection("jarvis-honcho-api", 8000, timeout=2)
    result = {"probe": "Honcho API /health", "checked_at": datetime.now(timezone.utc).isoformat()}
    try:
        connection.request("GET", "/health", headers={"Accept": "application/json"})
        response = connection.getresponse()
        result["http_status"] = response.status
        body = json.loads(response.read(8192)) if response.status == 200 else {}
        ok = isinstance(body, dict) and body.get("status") == "ok"
        result["status"] = "healthy" if ok else "unexpected_response"
    except (OSError, HTTPException, ValueError):
        result["status"] = "unverified"
    finally:
        connection.close()
    return result


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/v1/diagnostics/honcho-startup")
async def diagnose_honcho(authorization: str = Header(default="")):
    if not hmac.compare_digest(authorization.encode(), app.state.token):
        raise APIError(status_code=401, detail="ReMe lookup authentication required.")
    matches, health_result = await asyncio.gather(
        app.state.index.retrieve("Honcho startup API unhealthy embedding vector dimensions", limit=1),
        asyncio.to_thread(honcho_health),
    )
    identifier = next(iter(matches), None)
    procedure = None if identifier is None else {
        "source": f"ReMe procedures/{identifier}.md", "text": app.state.procedures[identifier],
    }
    return {"current_health": health_result, "verified_procedure": procedure}
