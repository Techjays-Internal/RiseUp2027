// One SQLite database, <state dir>/shop.db, holds everything the app reads and writes: the reference
// data (seeded from data/*.json), customers, cars, visits, parts stock, jobs, past cases, and the
// vectors used for search. Vectors come from a small embedding model that runs on this machine (no
// API call) and are searched with the sqlite-vec extension. If the model cannot load, search falls
// back to keywords.
import { DatabaseSync } from 'node:sqlite';
import * as sqliteVec from 'sqlite-vec';
import { mkdirSync, existsSync, readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const stateDir = () => process.env.AGENT_STATE_DIR ?? join(root, 'state');
export const EMBED_MODEL = process.env.EMBED_MODEL ?? 'Xenova/all-MiniLM-L6-v2';
const DIM = 384;

// Every table keeps its record as JSON in `data`, with the columns that are looked up or changed
// pulled out beside it. Rows come back in the order they were inserted.
const SCHEMA = `
  CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS services (sku TEXT PRIMARY KEY, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS parts (id INTEGER PRIMARY KEY, sku TEXT NOT NULL, in_stock INTEGER NOT NULL, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS technicians (id TEXT PRIMARY KEY, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS symptoms (id TEXT PRIMARY KEY, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS fault_codes (code TEXT PRIMARY KEY, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS known_issues (id TEXT PRIMARY KEY, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS scans (reg TEXT PRIMARY KEY, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS customers (phone TEXT PRIMARY KEY, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS vehicles (reg TEXT PRIMARY KEY, phone TEXT NOT NULL, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS visits (id INTEGER PRIMARY KEY, reg TEXT NOT NULL, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS jobs (seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, data TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
  CREATE TABLE IF NOT EXISTS docs (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, ref TEXT NOT NULL, hash TEXT NOT NULL, UNIQUE (kind, ref));
  CREATE VIRTUAL TABLE IF NOT EXISTS vec USING vec0(embedding float[${DIM}] distance_metric=cosine, kind text);`;

const opened = new Map();
function database() {
  const path = join(stateDir(), 'shop.db');
  if (opened.has(path)) return opened.get(path);
  mkdirSync(dirname(path), { recursive: true });
  const db = new DatabaseSync(path, { allowExtension: true });
  sqliteVec.load(db);
  db.exec('PRAGMA journal_mode = WAL; PRAGMA busy_timeout = 8000;');
  db.exec(SCHEMA);
  opened.set(path, db);
  if (!db.prepare("SELECT 1 FROM meta WHERE key = 'imported'").get()) importJson(db);
  seed(db);
  return db;
}
const tx = (db, work) => { db.exec('BEGIN IMMEDIATE'); try { const out = work(); db.exec('COMMIT'); return out; } catch (err) { db.exec('ROLLBACK'); throw err; } };
const rows = (sql, ...args) => database().prepare(sql).all(...args).map(r => JSON.parse(r.data));
const hashOf = text => createHash('sha1').update(EMBED_MODEL + '\n' + text).digest('hex');

// --- seeding from data/*.json ---------------------------------------------------
// The JSON files are the seed. Read-only reference tables are refilled whenever their file changes.
// Tables the app changes (customers, cars, visits, parts stock, cases) are filled once and after a reset.
const seedFile = name => JSON.parse(readFileSync(join(root, 'data', name), 'utf8'));
const REFERENCE = [
  ['settings', 'shop.json', file => [['shop', file]]],
  ['services', 'catalog.json', file => file.map(s => [s.sku, s])],
  ['technicians', 'technicians.json', file => file.map(t => [t.id, t])],
  ['symptoms', 'symptoms.json', file => file.map(s => [s.id, s])],
  ['fault_codes', 'fault_codes.json', file => file.map(c => [c.code, c])],
  ['known_issues', 'known_issues.json', file => file.map((k, i) => [`KI-${i + 1}`, { id: `KI-${i + 1}`, ...k }])],
  ['scans', 'scans.json', file => Object.entries(file).map(([reg, scan]) => [reg, { reg, ...scan }])],
];
function seed(db) {
  const meta = key => db.prepare('SELECT value FROM meta WHERE key = ?').get(key)?.value;
  const setMeta = (key, value) => db.prepare('INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)').run(key, value);
  for (const [table, name, toRows] of REFERENCE) {
    const text = readFileSync(join(root, 'data', name), 'utf8'), hash = hashOf(text);
    if (meta(`seed:${table}`) === hash) continue;
    const key = db.prepare(`PRAGMA table_info(${table})`).all()[0].name;
    tx(db, () => {
      db.exec(`DELETE FROM ${table}`);
      for (const [id, record] of toRows(JSON.parse(text))) db.prepare(`INSERT INTO ${table} (${key}, data) VALUES (?, ?)`).run(id, JSON.stringify(record));
      setMeta(`seed:${table}`, hash);
    });
  }
  if (meta('seeded')) return;
  tx(db, () => {
    for (const c of seedFile('customers.json')) {
      db.prepare('INSERT OR IGNORE INTO customers (phone, data) VALUES (?, ?)').run(c.phone, JSON.stringify({ phone: c.phone, name: c.name }));
      for (const v of c.vehicles) db.prepare('INSERT OR IGNORE INTO vehicles (reg, phone, data) VALUES (?, ?, ?)').run(v.reg, c.phone, JSON.stringify({ phone: c.phone, ...v }));
      for (const h of c.history) db.prepare('INSERT INTO visits (reg, data) VALUES (?, ?)').run(h.reg, JSON.stringify(h));
    }
    for (const p of seedFile('parts.json')) { const { in_stock, ...rest } = p; db.prepare('INSERT INTO parts (sku, in_stock, data) VALUES (?, ?, ?)').run(p.sku, in_stock, JSON.stringify(rest)); }
    if (existsSync(join(root, 'data', 'past_cases.json'))) for (const c of seedFile('past_cases.json')) db.prepare('INSERT OR IGNORE INTO cases (id, data) VALUES (?, ?)').run(c.id, JSON.stringify(c));
    setMeta('seeded', new Date().toISOString());
  });
}

// One-time import of the JSON files the app used before it had a database.
function importJson(db) {
  const read = name => (existsSync(join(stateDir(), name)) ? JSON.parse(readFileSync(join(stateDir(), name), 'utf8')) : null);
  const jobs = read('jobs.json') ?? [], records = read('records.json') ?? { customers: [], vehicles: [], history: [] };
  tx(db, () => {
    for (const j of jobs) db.prepare('INSERT OR IGNORE INTO jobs (id, data) VALUES (?, ?)').run(j.id, JSON.stringify(j));
    for (const c of records.customers) db.prepare('INSERT OR IGNORE INTO customers (phone, data) VALUES (?, ?)').run(c.phone, JSON.stringify({ phone: c.phone, name: c.name }));
    for (const v of records.vehicles) db.prepare('INSERT OR IGNORE INTO vehicles (reg, phone, data) VALUES (?, ?, ?)').run(v.reg, v.phone, JSON.stringify(v));
    for (const h of records.history) db.prepare('INSERT INTO visits (reg, data) VALUES (?, ?)').run(h.reg, JSON.stringify(h));
    db.prepare("INSERT INTO meta (key, value) VALUES ('imported', ?)").run(new Date().toISOString());
  });
}

// --- the store -------------------------------------------------------------------
export const store = {
  // Reference data
  shop: () => rows("SELECT data FROM settings WHERE key = 'shop'")[0],
  services: () => rows('SELECT data FROM services ORDER BY rowid'),
  technicians: () => rows('SELECT data FROM technicians ORDER BY rowid'),
  symptoms: () => rows('SELECT data FROM symptoms ORDER BY rowid'),
  faultCode: code => rows('SELECT data FROM fault_codes WHERE code = ?', String(code))[0] ?? null,
  count: table => Number(database().prepare(`SELECT COUNT(*) AS n FROM ${table}`).get().n),
  knownIssues: () => rows('SELECT data FROM known_issues ORDER BY rowid'),
  scan: reg => rows('SELECT data FROM scans WHERE reg = ?', String(reg ?? ''))[0] ?? null,
  // Parts: stock is a column because it changes when a job closes.
  parts: sku => database().prepare('SELECT id, in_stock, data FROM parts WHERE sku = ? ORDER BY id').all(String(sku)).map(r => ({ id: Number(r.id), in_stock: Number(r.in_stock), ...JSON.parse(r.data) })),
  usePart: (id, qty) => { database().prepare('UPDATE parts SET in_stock = MAX(in_stock - ?, 0) WHERE id = ?').run(qty, id); },
  // Customers, cars and visits
  customers: () => rows('SELECT data FROM customers ORDER BY rowid'),
  vehicles: () => rows('SELECT data FROM vehicles ORDER BY rowid'),
  visits: () => rows('SELECT data FROM visits ORDER BY id'),
  addCustomer: c => { database().prepare('INSERT INTO customers (phone, data) VALUES (?, ?)').run(c.phone, JSON.stringify(c)); },
  addVehicle: v => { database().prepare('INSERT INTO vehicles (reg, phone, data) VALUES (?, ?, ?)').run(v.reg, v.phone, JSON.stringify(v)); },
  addVisit: h => { database().prepare('INSERT INTO visits (reg, data) VALUES (?, ?)').run(h.reg, JSON.stringify(h)); },
  // Jobs. The id is assigned here so two jobs can never share one.
  jobs: () => rows('SELECT data FROM jobs ORDER BY seq'),
  job: id => rows('SELECT data FROM jobs WHERE id = ?', String(id))[0] ?? null,
  addJob(fields) {
    const db = database();
    return tx(db, () => {
      const seq = Number(db.prepare('SELECT COALESCE(MAX(seq), 0) + 1 AS n FROM jobs').get().n);
      const job = { id: `JOB-${seq}`, ...fields };
      db.prepare('INSERT INTO jobs (seq, id, data) VALUES (?, ?, ?)').run(seq, job.id, JSON.stringify(job));
      return job;
    });
  },
  saveJob: job => { database().prepare('UPDATE jobs SET data = ? WHERE id = ?').run(JSON.stringify(job), job.id); },
  // Cases: the seed cases plus one per job closed in the app.
  cases: () => rows('SELECT data FROM cases ORDER BY rowid'),
  addCase: c => { database().prepare('INSERT OR REPLACE INTO cases (id, data) VALUES (?, ?)').run(c.id, JSON.stringify(c)); },
  // Back to the seed data: jobs gone, stock and customers as in data/. Vectors are kept; the next
  // search drops the ones whose record no longer exists.
  reset() {
    const db = database();
    tx(db, () => {
      for (const t of ['jobs', 'customers', 'vehicles', 'visits', 'cases', 'parts']) db.exec(`DELETE FROM ${t}`);
      db.exec("DELETE FROM meta WHERE key = 'seeded'");
    });
    seed(db);
  },
};

// --- embeddings ----------------------------------------------------------------
let extractor = null, vectorsOff = process.env.VECTOR_SEARCH === 'off';
async function embed(texts) {
  if (vectorsOff) return null;
  try {
    extractor ??= import('@huggingface/transformers').then(m => m.pipeline('feature-extraction', EMBED_MODEL, { dtype: 'q8' }));
    const out = await (await extractor)(texts, { pooling: 'mean', normalize: true });
    return out.tolist();
  } catch (err) {
    vectorsOff = true;
    console.error(`Vector search is off (${err.message}). Using keyword search only.`);
    return null;
  }
}
export const vectorSearchOn = () => !vectorsOff;
const blob = vector => new Uint8Array(new Float32Array(vector).buffer);

// Make the vector table match `docs` ([{ kind, ref, text }]): embed what is new or changed, drop
// what is gone. Unchanged documents cost one hash comparison.
async function sync(db, docs) {
  const have = new Map(db.prepare('SELECT id, kind, ref, hash FROM docs').all().map(r => [`${r.kind}\n${r.ref}`, r]));
  const want = new Map(docs.map(d => [`${d.kind}\n${d.ref}`, { ...d, hash: hashOf(d.text) }]));
  const stale = [...have].filter(([key, r]) => want.get(key)?.hash !== r.hash).map(([, r]) => r);
  const fresh = [...want.values()].filter(d => have.get(`${d.kind}\n${d.ref}`)?.hash !== d.hash);
  if (!stale.length && !fresh.length) return true;
  const vectors = [];
  for (let i = 0; i < fresh.length; i += 32) {
    const batch = await embed(fresh.slice(i, i + 32).map(d => d.text));
    if (!batch) return false;
    vectors.push(...batch);
  }
  tx(db, () => {
    for (const r of stale) { db.prepare('DELETE FROM vec WHERE rowid = ?').run(BigInt(r.id)); db.prepare('DELETE FROM docs WHERE id = ?').run(r.id); }
    fresh.forEach((d, i) => {
      const gone = db.prepare('SELECT id FROM docs WHERE kind = ? AND ref = ?').get(d.kind, d.ref); // another process got there first
      if (gone) { db.prepare('DELETE FROM vec WHERE rowid = ?').run(BigInt(gone.id)); db.prepare('DELETE FROM docs WHERE id = ?').run(gone.id); }
      const id = BigInt(db.prepare('INSERT INTO docs (kind, ref, hash) VALUES (?, ?, ?)').run(d.kind, d.ref, d.hash).lastInsertRowid);
      db.prepare('INSERT INTO vec (rowid, embedding, kind) VALUES (?, ?, ?)').run(id, blob(vectors[i]), d.kind);
    });
  });
  return true;
}

// --- search ------------------------------------------------------------------------
let documents = () => [], syncing = Promise.resolve(true);
// tools.mjs registers how records become searchable text; the index is brought up to date before each search.
export function registerKnowledge(docs) { documents = docs; }

// Nearest records of one kind by meaning. Returns [{ ref, similarity }] best first, or null when
// vector search is unavailable.
export async function vectorSearch(kind, query, k = 5) {
  if (vectorsOff) return null;
  const db = database();
  syncing = syncing.then(() => sync(db, documents()), () => false);
  if (!(await syncing)) return null;
  const [vector] = (await embed([query])) ?? [];
  if (!vector) return null;
  const ref = db.prepare('SELECT ref FROM docs WHERE id = ?');
  return db.prepare('SELECT rowid, distance FROM vec WHERE embedding MATCH ? AND k = ? AND kind = ?').all(blob(vector), BigInt(k), kind)
    .map(h => ({ ref: ref.get(h.rowid)?.ref, similarity: 1 - h.distance })).filter(h => h.ref);
}
