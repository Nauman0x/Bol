"""compare_chat.py : live side-by-side chat with base Qwen2.5-7B, LoRA c1 and LoRA v2 (one llama-server, per-request LoRA).

Start the model server first (WSL), adapters loaded but off by default:
    bash scripts/compare_serve.sh            # llama-server on :8091 with lora-c1 (id 0) and lora-v2 (id 1)
then this page (WSL or Windows, stdlib only):
    python scripts/compare_chat.py [--port 7861] [--llm http://127.0.0.1:8091]
and open http://127.0.0.1:7861. Each column keeps its own history, so every model sees its own earlier replies.
All three get the same system prompt (rules + business card + AGENT GENDER line from scripts/prompts.py)."""
import argparse, concurrent.futures as cf, json, pathlib, sys, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from prompts import system_prompt, _BIZ  # noqa: E402
from gender_check import M1, F1, g  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=7861)
ap.add_argument("--llm", default="http://127.0.0.1:8091")
a = ap.parse_args()

MODELS = {"base": [0.0, 0.0], "c1": [1.0, 0.0], "v2": [0.0, 1.0]}  # scales for lora id 0 (c1), id 1 (v2)
BIZ = [{"id": k, "name": v["type"], "unseen": v["split"] == "test"} for k, v in _BIZ.items()]


def ask(model, biz, gender, history, user):
    msgs = [{"role": "system", "content": system_prompt(biz, gender or None)}, *history, {"role": "user", "content": user}]
    body = {"messages": msgs, "max_tokens": 120, "temperature": 0,
            "lora": [{"id": i, "scale": s} for i, s in enumerate(MODELS[model])]}
    req = urllib.request.Request(a.llm + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            txt = json.load(r)["choices"][0]["message"]["content"].strip()
    except Exception as e:  # show the error in the column instead of failing the whole turn
        txt = f"[error: {e}]"
    gv = g(txt, M1, F1)
    return {"reply": txt, "ms": int((time.time() - t) * 1000), "words": len(txt.split()),
            "self_gender": {"m": "male", "f": "female", "mf": "mixed", "": ""}[gv]}


class H(BaseHTTPRequestHandler):
    def log_message(self, *x): pass

    def send(self, code, body, ctype="application/json"):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if self.path == "/api/biz": return self.send(200, json.dumps(BIZ))
        self.send(200, PAGE, "text/html; charset=utf-8")

    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with cf.ThreadPoolExecutor(3) as ex:
            fut = {m: ex.submit(ask, m, q["biz"], q.get("gender"), q["histories"].get(m, []), q["user"]) for m in MODELS}
            self.send(200, json.dumps({m: f.result() for m, f in fut.items()}, ensure_ascii=False))


PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Urdish model compare</title><style>
:root{--bg:#f6f5f2;--card:#fff;--ink:#1d1d1f;--mute:#6b6b70;--line:#e3e1dc;--acc:#0f6e56;--user:#e8f3ef}
@media (prefers-color-scheme:dark){:root{--bg:#161618;--card:#202023;--ink:#ececee;--mute:#9a9aa0;--line:#323236;--acc:#5cc4a4;--user:#1d3a32}}
*{box-sizing:border-box}body{margin:0;font:15px/1.45 system-ui,Segoe UI,sans-serif;background:var(--bg);color:var(--ink);height:100vh;display:flex;flex-direction:column}
header{display:flex;gap:12px;align-items:center;flex-wrap:wrap;padding:10px 16px;border-bottom:1px solid var(--line);background:var(--card)}
header h1{font-size:16px;margin:0 8px 0 0}select,button,input{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px 10px}
button{cursor:pointer}button.primary{background:var(--acc);border-color:var(--acc);color:#fff}
main{flex:1;display:grid;grid-template-columns:repeat(3,1fr);gap:12px;padding:12px 16px;min-height:0}
.col{background:var(--card);border:1px solid var(--line);border-radius:12px;display:flex;flex-direction:column;min-height:0}
.col h2{font-size:14px;margin:0;padding:10px 12px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between}
.col h2 small{color:var(--mute);font-weight:400}.log{flex:1;overflow:auto;padding:10px 12px;display:flex;flex-direction:column;gap:8px}
.msg{padding:8px 10px;border-radius:10px;max-width:92%}.u{background:var(--user);align-self:flex-end}.a{border:1px solid var(--line)}
.meta{font-size:12px;color:var(--mute);margin-top:4px}.bad{color:#c0392b;font-weight:600}
footer{display:flex;gap:8px;padding:10px 16px;border-top:1px solid var(--line);background:var(--card)}footer input{flex:1}
.note{font-size:12px;color:var(--mute)}</style></head><body>
<header><h1>Urdish model compare</h1>
<label>Business <select id=biz></select></label>
<label>Agent <select id=gender><option value=female>female</option><option value=male>male</option><option value="">(no gender line)</option></select></label>
<button id=reset>New conversation</button><span class=note>Same prompt for all three. Greedy, max 120 tokens. Each column keeps its own history.</span></header>
<main><div class=col data-m=base><h2>Base Qwen2.5-7B <small>no fine-tune</small></h2><div class=log></div></div>
<div class=col data-m=c1><h2>c1 <small>old: 120 turns, 2 businesses</small></h2><div class=log></div></div>
<div class=col data-m=v2><h2>v2 <small>new: 500 dialogues, 8 businesses</small></h2><div class=log></div></div></main>
<footer><input id=q placeholder="Type as the customer, e.g. bhai 2 zinger bhej do, kitna banega?" autocomplete=off><button class=primary id=send>Send</button></footer>
<script>
const H={base:[],c1:[],v2:[]};const $=s=>document.querySelector(s);
fetch('/api/biz').then(r=>r.json()).then(bs=>{for(const b of bs){const o=document.createElement('option');o.value=b.id;o.textContent=b.name+(b.unseen?'  (unseen in training)':'');$('#biz').append(o)}});
function add(m,cls,text,meta){const d=document.createElement('div');d.className='msg '+cls;d.textContent=text;if(meta){const s=document.createElement('div');s.className='meta';s.innerHTML=meta;d.append(s)}const l=document.querySelector(`.col[data-m=${m}] .log`);l.append(d);l.scrollTop=l.scrollHeight;return d}
function reset(){for(const m in H){H[m]=[];document.querySelector(`.col[data-m=${m}] .log`).innerHTML=''}}
$('#reset').onclick=reset;$('#biz').onchange=reset;$('#gender').onchange=reset;
async function send(){const q=$('#q').value.trim();if(!q)return;$('#q').value='';$('#send').disabled=true;
 const wait={};for(const m in H){add(m,'u',q);wait[m]=add(m,'a','…')}
 const g=$('#gender').value;
 const r=await fetch('/api/chat',{method:'POST',body:JSON.stringify({biz:$('#biz').value,gender:g,user:q,histories:H})}).then(r=>r.json());
 for(const m in r){const x=r[m];const want=g;let gm='';if(x.self_gender){const ok=!want||x.self_gender===want;gm=` · speaks as <span class=${ok?'':'bad'}>${x.self_gender}</span>`}
  const over=x.words>35?' <span class=bad>(over 35)</span>':'';
  wait[m].textContent=x.reply;const s=document.createElement('div');s.className='meta';s.innerHTML=`${x.ms} ms · ${x.words} words${over}${gm}`;wait[m].append(s);
  H[m].push({role:'user',content:q},{role:'assistant',content:x.reply})}
 $('#send').disabled=false;$('#q').focus()}
$('#send').onclick=send;$('#q').addEventListener('keydown',e=>{if(e.key==='Enter')send()});
</script></body></html>"""

if __name__ == "__main__":
    # this llama.cpp build loads adapters at scale 1.0 even with --lora-init-without-apply: zero them globally so a
    # request that asks for "base" really gets the plain model (each request still sets its own scales)
    z = urllib.request.Request(a.llm + "/lora-adapters", json.dumps([{"id": 0, "scale": 0}, {"id": 1, "scale": 0}]).encode(),
                               {"Content-Type": "application/json"})
    urllib.request.urlopen(z, timeout=10).read()
    print(f"open http://127.0.0.1:{a.port}  (model server {a.llm})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", a.port), H).serve_forever()
