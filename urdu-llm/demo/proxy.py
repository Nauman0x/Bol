"""proxy.py : the only thing the public demo can reach. It sits between the Vercel page and the local llama-server (v2),
builds the system prompt itself (scripts/prompts.py, the same prompt as training and evaluation) and enforces limits,
so the raw llama-server is never exposed.

  POST /chat  {"biz": "rest", "gender": "female", "model": "base"|"c1"|"v2", "messages": [{"role": "user"|"assistant", "content": "..."}]}
       header X-Demo-Key: <DEMO_KEY>  ->  {"reply": "...", "ms": 412}
  GET  /health

Env: DEMO_KEY (required), LLM_URL (default http://127.0.0.1:8080). Greedy decoding, 120 tokens max, like the evaluation.
Models = adapter scales on the one llama-server (scripts/serve_v2.sh: id 0 = lora-v2, id 1 = lora-c1); base = both off.
Prompt cache is off so each model's reply is computed fresh and the three stay comparable.
  DEMO_KEY=... python demo/proxy.py   (port 8095)"""
import asyncio, os, pathlib, sys, time
from collections import deque

import httpx
import uvicorn
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from prompts import _BIZ, system_prompt  # noqa: E402

KEY = os.environ["DEMO_KEY"]
LLM = os.environ.get("LLM_URL", "http://127.0.0.1:8080")
MAX_MSGS, MAX_CHARS, PER_MIN = 20, 500, 60
MODELS = {"base": [0.0, 0.0], "c1": [0.0, 1.0], "v2": [1.0, 0.0]}  # scales for adapter id 0 (v2), id 1 (c1)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
gate = asyncio.Semaphore(2)  # llama-server runs --parallel 2
recent = deque()


class Msg(BaseModel):
    role: str
    content: str


class Chat(BaseModel):
    biz: str
    gender: str = "female"
    model: str = "v2"
    messages: list[Msg]


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/chat")
async def chat(c: Chat, x_demo_key: str = Header(default="")):
    if x_demo_key != KEY: raise HTTPException(401, "bad key")
    if c.biz not in _BIZ or c.gender not in ("female", "male") or c.model not in MODELS:
        raise HTTPException(400, "unknown business, gender or model")
    msgs = c.messages[-MAX_MSGS:]
    if not msgs or msgs[-1].role != "user": raise HTTPException(400, "last message must be the caller's")
    if any(m.role not in ("user", "assistant") or len(m.content) > MAX_CHARS for m in msgs):
        raise HTTPException(400, f"roles user/assistant only, {MAX_CHARS} characters per message")
    now = time.time()
    while recent and now - recent[0] > 60: recent.popleft()
    if len(recent) >= PER_MIN: raise HTTPException(429, "too many requests, wait a minute")
    recent.append(now)
    body = {"messages": [{"role": "system", "content": system_prompt(c.biz, c.gender)}] + [m.model_dump() for m in msgs],
            "max_tokens": 120, "temperature": 0, "cache_prompt": False,
            "lora": [{"id": i, "scale": s} for i, s in enumerate(MODELS[c.model])]}
    async with gate:
        t = time.perf_counter()
        async with httpx.AsyncClient(timeout=60) as h:
            r = await h.post(f"{LLM}/v1/chat/completions", json=body)
        ms = round((time.perf_counter() - t) * 1000)
    if r.status_code != 200: raise HTTPException(502, "model server error")
    return {"reply": r.json()["choices"][0]["message"]["content"].strip(), "ms": ms, "model": c.model}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8095)
