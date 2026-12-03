// GET /api/audio/<sample id>: one clip's audio bytes from Neon.
import { neon } from "@neondatabase/serverless";

export default async function handler(req, res) {
  const id = Number.parseInt(req.query.id, 10);
  if (!Number.isSafeInteger(id) || id <= 0) return res.status(400).json({ error: "bad id" });
  try {
    const sql = neon(process.env.DATABASE_URL);
    const rows = await sql`SELECT mime, encode(audio, 'base64') AS b64 FROM samples WHERE id = ${id}`;
    if (!rows.length) return res.status(404).json({ error: "not found" });
    const body = Buffer.from(rows[0].b64, "base64");
    res.setHeader("Content-Type", rows[0].mime);
    res.setHeader("Content-Length", body.length);
    // URLs carry ?v=<updated_at>, so a replaced clip gets a new URL and old ones can be cached.
    res.setHeader("Cache-Control", "public, max-age=86400, s-maxage=86400, immutable");
    res.status(200).end(body);
  } catch (e) {
    console.error(e);
    res.status(500).json({ error: "database unavailable" });
  }
}
