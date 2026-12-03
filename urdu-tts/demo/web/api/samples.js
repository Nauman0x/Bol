// GET /api/samples: the whole demo (voices, sentence sets, sentences, audio URLs, CER) read live from Neon.
import { neon } from "@neondatabase/serverless";

const METRIC =
  "Whisper large-v3-turbo character error rate (CER) against the script; lower is clearer. " +
  "Whisper makes its own Urdu mistakes, so compare voices rather than reading numbers as absolute.";

export default async function handler(req, res) {
  try {
    const sql = neon(process.env.DATABASE_URL);
    const [voices, sets, sentences, samples] = await Promise.all([
      sql`SELECT id, name, base, data, seen_set, is_real, color FROM voices ORDER BY sort, id`,
      sql`SELECT id, name, note FROM sentence_sets ORDER BY sort, id`,
      sql`SELECT set_id, id, text FROM sentences ORDER BY set_id, sort, id`,
      sql`SELECT id, voice_id, set_id, sentence_id, cer,
                 (extract(epoch FROM updated_at) * 1000)::bigint::text AS ver FROM samples`,
    ]);

    const out = sets.map((s) => {
      const rows = sentences.filter((x) => x.set_id === s.id);
      const mine = samples.filter((x) => x.set_id === s.id);
      const scores = {};
      for (const v of voices) {
        const cers = mine.filter((x) => x.voice_id === v.id && x.cer != null).map((x) => x.cer);
        if (cers.length) {
          const sorted = [...cers].sort((a, b) => a - b);
          scores[v.id] = {
            mean: cers.reduce((a, b) => a + b, 0) / cers.length,
            median: sorted[Math.floor((sorted.length - 1) / 2)],
            n: cers.length,
          };
        }
      }
      const real = voices.find((v) => v.is_real && mine.some((x) => x.voice_id === v.id));
      return {
        id: s.id, name: s.name, note: s.note, real: real ? real.id : null, scores,
        sentences: rows.map((r) => {
          const row = { id: r.id, text: r.text, audio: {}, cer: {} };
          for (const x of mine.filter((m) => m.sentence_id === r.id)) {
            row.audio[x.voice_id] = `/api/audio/${x.id}?v=${x.ver}`;
            if (x.cer != null) row.cer[x.voice_id] = x.cer;
          }
          return row;
        }),
      };
    });

    const updated = samples.reduce((a, x) => Math.max(a, Number(x.ver)), 0);
    res.setHeader("Access-Control-Allow-Origin", "*");
    res.setHeader("Cache-Control", "public, s-maxage=30, stale-while-revalidate=300");
    res.status(200).json({
      title: "BOL Urdu TTS: voice comparison",
      generated: new Date(updated).toISOString().slice(0, 10),
      metric: METRIC,
      voices: voices.filter((v) => !v.is_real),
      real_voices: Object.fromEntries(voices.filter((v) => v.is_real).map((v) => [v.id, v.name])),
      colors: Object.fromEntries(voices.filter((v) => v.color).map((v) => [v.id, v.color])),
      seen_sets: Object.fromEntries(voices.filter((v) => v.seen_set).map((v) => [v.id, v.seen_set])),
      sets: out,
    });
  } catch (e) {
    console.error(e);
    res.status(500).json({ error: "database unavailable" });
  }
}
