// Upload demo samples into Neon; the live site (/api/samples) reflects them within ~30 s, no redeploy.
//
//   node upload.mjs --site ../site                 # everything build.sh made (samples.json + audio/*.mp3)
//   node upload.mjs --site ../site --voice bol_esha    # only one voice's clips (repeatable)
//   node upload.mjs --delete-voice bol_esha            # remove a voice and its clips
//
// DATABASE_URL comes from the environment or .env.local (written by `vercel env pull`).
// Creates the tables (schema.sql) if they do not exist. Upserts, so re-running replaces clips.
import { readFileSync, existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { neon } from "@neondatabase/serverless";

const HERE = dirname(fileURLToPath(import.meta.url));
const COLORS = {
  stock: "#78716c", rasa_female: "#db2777", rasa_male: "#2563eb", bol_esha: "#0f766e",
  real_rasa_female: "#9d174d", real_rasa_male: "#1e40af",
};

function loadEnv() {
  if (process.env.DATABASE_URL) return;
  const file = join(HERE, ".env.local");
  if (!existsSync(file)) return;
  for (const line of readFileSync(file, "utf8").split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*"?(.*?)"?\s*$/);
    if (m && !process.env[m[1]]) process.env[m[1]] = m[2];
  }
}

function args() {
  const a = { site: null, voices: [], deleteVoices: [] };
  const argv = process.argv.slice(2);
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--site") a.site = argv[++i];
    else if (argv[i] === "--voice") a.voices.push(argv[++i]);
    else if (argv[i] === "--delete-voice") a.deleteVoices.push(argv[++i]);
    else throw new Error(`unknown argument ${argv[i]}`);
  }
  return a;
}

async function main() {
  loadEnv();
  if (!process.env.DATABASE_URL) throw new Error("DATABASE_URL not set (run `vercel env pull .env.local`)");
  const sql = neon(process.env.DATABASE_URL);
  const opt = args();

  const schema = readFileSync(join(HERE, "schema.sql"), "utf8").replace(/--[^\n]*/g, "");
  for (const stmt of schema.split(";").map((s) => s.trim()).filter(Boolean)) {
    await sql.query(stmt);
  }
  for (const v of opt.deleteVoices) {
    await sql`DELETE FROM voices WHERE id = ${v}`;
    console.log(`deleted voice ${v}`);
  }
  if (!opt.site) return;

  const site = resolve(opt.site);
  const m = JSON.parse(readFileSync(join(site, "samples.json"), "utf8"));
  const wanted = (id) => !opt.voices.length || opt.voices.includes(id);

  let sort = 0;
  for (const v of m.voices) {
    if (!wanted(v.id)) { sort++; continue; }
    await sql`INSERT INTO voices (id, name, base, data, seen_set, is_real, color, sort)
              VALUES (${v.id}, ${v.name}, ${v.base}, ${v.data}, ${v.seen_set}, false, ${COLORS[v.id] ?? null}, ${sort++})
              ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, base = EXCLUDED.base, data = EXCLUDED.data,
                seen_set = EXCLUDED.seen_set, color = EXCLUDED.color, sort = EXCLUDED.sort`;
  }
  for (const [id, name] of Object.entries(m.real_voices || {})) {
    if (!wanted(id)) { sort++; continue; }
    const seen = id.replace(/^real_/, "seen_");
    await sql`INSERT INTO voices (id, name, seen_set, is_real, color, sort)
              VALUES (${id}, ${name}, ${seen}, true, ${COLORS[id] ?? null}, ${sort++})
              ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, seen_set = EXCLUDED.seen_set,
                color = EXCLUDED.color, sort = EXCLUDED.sort`;
  }

  let n = 0;
  for (const [si, s] of m.sets.entries()) {
    await sql`INSERT INTO sentence_sets (id, name, note, sort) VALUES (${s.id}, ${s.name}, ${s.note}, ${si})
              ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, note = EXCLUDED.note, sort = EXCLUDED.sort`;
    for (const [ri, r] of s.sentences.entries()) {
      await sql`INSERT INTO sentences (set_id, id, text, sort) VALUES (${s.id}, ${r.id}, ${r.text}, ${ri})
                ON CONFLICT (set_id, id) DO UPDATE SET text = EXCLUDED.text, sort = EXCLUDED.sort`;
      for (const [voice, url] of Object.entries(r.audio)) {
        if (!wanted(voice)) continue;
        const b64 = readFileSync(join(site, url.replace(/^\//, ""))).toString("base64");
        await sql`INSERT INTO samples (voice_id, set_id, sentence_id, cer, mime, audio)
                  VALUES (${voice}, ${s.id}, ${r.id}, ${r.cer[voice] ?? null}, 'audio/mpeg', decode(${b64}, 'base64'))
                  ON CONFLICT (voice_id, set_id, sentence_id) DO UPDATE SET cer = EXCLUDED.cer, mime = EXCLUDED.mime,
                    audio = EXCLUDED.audio, updated_at = now()`;
        n++;
      }
    }
  }
  const [{ count }] = await sql`SELECT count(*)::int AS count FROM samples`;
  console.log(`uploaded ${n} clips; ${count} clips in the database`);
}

main().catch((e) => { console.error(e.message || e); process.exit(1); });
