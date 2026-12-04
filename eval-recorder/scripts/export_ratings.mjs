// Write listening-test ratings to exports/ratings.csv (exports/ is git-ignored). Reads .env.local.
// Run from eval-recorder: node scripts/export_ratings.mjs
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import pg from 'pg';

try {
  for (const line of readFileSync('.env.local', 'utf8').split(/\r?\n/)) {
    const m = line.match(/^([A-Z_]+)=(.*)$/);
    if (m && !(m[1] in process.env)) process.env[m[1]] = m[2];
  }
} catch {}
const url = process.env.AIVEN_DATABASE_URL;
if (!url) throw new Error('AIVEN_DATABASE_URL missing');
const ca = process.env.AIVEN_CA_CERT;
const pool = new pg.Pool({
  connectionString: url.replace(/[?&]sslmode=[^&]*/g, '').replace(/\?$/, ''),
  ssl: ca ? { ca } : { rejectUnauthorized: false },
});
const { rows } = await pool.query(`
  SELECT r.rater_id, r.kind, a.system AS system_a, b.system AS system_b, a.sentence_id, r.score, r.choice
  FROM evalrec.ratings r
  JOIN evalrec.stimuli a ON a.id = r.stim_a
  LEFT JOIN evalrec.stimuli b ON b.id = r.stim_b
  ORDER BY r.rater_id, r.trial_idx`);
mkdirSync('exports', { recursive: true });
const cols = ['rater_id', 'kind', 'system_a', 'system_b', 'sentence_id', 'score', 'choice'];
writeFileSync('exports/ratings.csv', [cols.join(','), ...rows.map((r) => cols.map((c) => r[c] ?? '').join(','))].join('\n'));
console.log(`${rows.length} ratings -> exports/ratings.csv`);
await pool.end();
