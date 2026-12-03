"""arm_a_agent.py : Arm A (closed platform) for the agent layer: ElevenLabs Agents answering the same 70 held-out
caller turns as base / c1 / v2, with the same system prompt (rules + business card + AGENT GENDER, scripts/prompts.py).

  create  one agent per business (rest, clinic), text-only, platform-default LLM unless --llm is given
          -> data/work/arm_a/agents.json
  run     every eval40 + probe30 turn in a fresh text-only conversation -> data/work/eval/<set>_elevenlabs.jsonl
          (same row format as gen_eval.py, so eval_blind.py / taxonomy.py can add it as a fourth arm)
  delete  remove the agents created here

The 10 turns that carry an earlier agent line are sent with that line quoted at the start of the caller's message
("pichli baat: ..."), because a fresh conversation cannot be seeded with an agent turn; each row is flagged
history_inlined so the comparison can be reported with and without them.
Key: ELEVENLABS_API_KEY in the environment. Docs checked 2026-12-02: wss://api.elevenlabs.io/v1/convai/conversation,
conversation_initiation_client_data with conversation_config_override.conversation.text_only, client "user_message",
server "agent_response". Read the Prohibited Use Policy note in urdu-eval/scripts/arm_a_elevenlabs.py first.
  python scripts/arm_a_agent.py create [--gender female] [--llm gemini-2.5-flash]
  python scripts/arm_a_agent.py run
  python scripts/arm_a_agent.py delete"""
import argparse, asyncio, json, os, pathlib, sys, time

import httpx
import websockets

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from prompts import system_prompt  # noqa: E402

API = "https://api.elevenlabs.io/v1"
STATE = ROOT / "data/work/arm_a/agents.json"
SETS = {"eval40": ROOT / "data/sft/eval_40.jsonl", "probe30": ROOT / "data/bakeoff/probe_30.jsonl"}


def key():
    k = os.environ.get("ELEVENLABS_API_KEY")
    if not k: sys.exit("set ELEVENLABS_API_KEY in the environment first")
    return k


def create(a):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    agents = {}
    for biz in ("rest", "clinic"):
        agent = {"prompt": {"prompt": system_prompt(biz, a.gender)}, "first_message": "", "language": a.language}
        if a.llm: agent["prompt"]["llm"] = a.llm
        body = {"name": f"bol-arm-a-{biz}", "tags": ["bol-benchmark"],
                "conversation_config": {"agent": agent, "conversation": {"text_only": True, "client_events": ["agent_response"]}},
                "platform_settings": {"overrides": {"conversation_config_override": {"conversation": {"text_only": True}}}}}
        r = httpx.post(f"{API}/convai/agents/create", headers={"xi-api-key": key()}, json=body, timeout=60)
        if r.status_code in (400, 422) and a.language != "en":  # language rejected; auth errors must not trigger this
            print(f"{biz}: language '{a.language}' refused ({r.status_code}: {r.text[:200]}); retrying with 'en'")
            agent["language"] = "en"
            r = httpx.post(f"{API}/convai/agents/create", headers={"xi-api-key": key()}, json=body, timeout=60)
        r.raise_for_status()
        agents[biz] = {"agent_id": r.json()["agent_id"], "language": agent["language"], "llm": a.llm or "platform default",
                       "gender": a.gender}
        print(biz, agents[biz])
    STATE.write_text(json.dumps(agents, indent=1), encoding="utf-8")


async def ask(agent_id, text, timeout=45):
    signed = httpx.get(f"{API}/convai/conversation/get-signed-url", params={"agent_id": agent_id},
                       headers={"xi-api-key": key()}, timeout=30).json()["signed_url"]
    async with websockets.connect(signed, max_size=2 ** 22) as ws:
        await ws.send(json.dumps({"type": "conversation_initiation_client_data",
                                  "conversation_config_override": {"conversation": {"text_only": True}}}))
        t0 = None; deadline = time.time() + timeout
        while time.time() < deadline:
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=deadline - time.time()))
            kind = msg.get("type")
            if kind == "ping":
                await ws.send(json.dumps({"type": "pong", "event_id": msg["ping_event"]["event_id"]}))
            elif kind == "conversation_initiation_metadata" and t0 is None:
                t0 = time.perf_counter(); await ws.send(json.dumps({"type": "user_message", "text": text}))
            elif kind == "agent_response" and t0 is not None:
                return msg["agent_response_event"]["agent_response"].strip(), time.perf_counter() - t0
    return "[no reply: timeout]", float(timeout)


def run(a):
    agents = json.loads(STATE.read_text(encoding="utf-8"))
    for name, path in SETS.items():
        out = []
        for l in path.read_text(encoding="utf-8").splitlines():
            if not l.strip(): continue
            t = json.loads(l)
            text = t["user"]
            if t["history"]:
                prev = " ".join(h["content"] for h in t["history"] if h["role"] == "assistant")
                text = f"(pichli baat: agent ne kaha tha \"{prev}\") {text}"
            reply, secs = asyncio.run(ask(agents[t["biz"]]["agent_id"], text))
            out.append({"id": t["id"], "tag": t["tag"], "model": f"{name}_elevenlabs", "reply": reply,
                        "seconds_to_full_reply": round(secs, 2), "history_inlined": bool(t["history"])})
            print(t["id"], f"{secs:.1f}s", reply[:80], flush=True)
        p = ROOT / f"data/work/eval/{name}_elevenlabs.jsonl"
        p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in out), encoding="utf-8")
        print("wrote", p)


def delete(a):
    for biz, v in json.loads(STATE.read_text(encoding="utf-8")).items():
        r = httpx.delete(f"{API}/convai/agents/{v['agent_id']}", headers={"xi-api-key": key()}, timeout=30)
        print(biz, r.status_code)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("create"); c.add_argument("--gender", default="female"); c.add_argument("--llm", default=None)
    c.add_argument("--language", default="ur")
    sp.add_parser("run"); sp.add_parser("delete")
    a = ap.parse_args(); {"create": create, "run": run, "delete": delete}[a.cmd](a)
