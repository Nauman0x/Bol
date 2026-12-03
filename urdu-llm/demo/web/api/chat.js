// Vercel function: checks the access code, then forwards the chat to the proxy on the team's PC (Cloudflare tunnel).
// Env (Vercel project settings): TUNNEL_URL, DEMO_KEY (shared with proxy.py), ACCESS_CODE (given to people who may try it).
export default async function handler(req, res) {
  if (req.method !== "POST") return res.status(405).json({ error: "POST only" });
  const { code, biz, gender, model, messages } = req.body || {};
  if (!process.env.ACCESS_CODE || code !== process.env.ACCESS_CODE) return res.status(401).json({ error: "wrong access code" });
  try {
    const r = await fetch(`${process.env.TUNNEL_URL}/chat`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-demo-key": process.env.DEMO_KEY },
      body: JSON.stringify({ biz, gender, model, messages }),
      signal: AbortSignal.timeout(55000),
    });
    const data = await r.json().catch(() => ({ error: "bad response" }));
    if (!r.ok) return res.status(r.status).json({ error: data.detail || data.error || "model error" });
    return res.status(200).json(data);
  } catch (e) {
    return res.status(503).json({ error: "the model PC is offline (tunnel not reachable)" });
  }
}
