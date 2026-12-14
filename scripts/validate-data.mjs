// Checks that the data files agree with each other. Run: node scripts/validate-data.mjs
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const dir = join(dirname(fileURLToPath(import.meta.url)), '..', 'data');
const load = name => JSON.parse(readFileSync(join(dir, name), 'utf8'));
const problems = [], warnings = [];
const need = (ok, msg) => { if (!ok) problems.push(msg); };
const text = v => typeof v === 'string' && v.trim().length > 0;
const unique = (items, key, file) => { const seen = new Set(); for (const i of items) { need(!seen.has(i[key]), `${file}: duplicate ${key} ${i[key]}`); seen.add(i[key]); } };

const catalog = load('catalog.json'), parts = load('parts.json'), symptoms = load('symptoms.json'), codes = load('fault_codes.json');
const issues = load('known_issues.json'), scans = load('scans.json'), customers = load('customers.json'), technicians = load('technicians.json');
const skus = new Set(catalog.map(s => s.sku));
const skills = new Set(technicians.flatMap(t => t.skills));
const CATEGORIES = ['diagnosis', 'maintenance', 'repair', 'replacement', 'add-on'];

unique(catalog, 'sku', 'catalog');
for (const s of catalog) {
  need(text(s.sku) && text(s.name) && text(s.keywords), `catalog ${s.sku}: sku, name and keywords are required`);
  need(CATEGORIES.includes(s.category), `catalog ${s.sku}: category ${s.category}`);
  need(typeof s.labor_hours === 'number' && typeof s.parts_price === 'number', `catalog ${s.sku}: labor_hours and parts_price must be numbers`);
  need(skills.has(s.skill), `catalog ${s.sku}: no technician has skill "${s.skill}"`);
  for (const r of s.requires ?? []) need(skus.has(r), `catalog ${s.sku}: requires unknown ${r}`);
  if (s.parts_price > 0 && !parts.some(p => p.sku === s.sku)) warnings.push(`catalog ${s.sku}: has a parts price but no row in parts.json`);
}
for (const p of parts) {
  need(skus.has(p.sku), `parts: unknown sku ${p.sku}`);
  need(text(p.part) && Number.isInteger(p.in_stock) && text(p.supplier) && Number.isInteger(p.order_eta_days), `parts ${p.sku}: part, in_stock, supplier, order_eta_days`);
  need(p.fits === 'all' || (Array.isArray(p.fits) && p.fits.length), `parts ${p.sku}: fits must be "all" or a list`);
}
unique(symptoms, 'id', 'symptoms');
for (const s of symptoms) {
  need(text(s.id) && text(s.symptom) && text(s.keywords), `symptom ${s.id}: id, symptom, keywords`);
  need(Array.isArray(s.ask) && s.ask.length >= 2 && s.ask.length <= 6 && s.ask.every(text), `symptom ${s.id}: ask needs 2 to 6 questions`);
  need(Array.isArray(s.safety_rules) && s.safety_rules.length && s.safety_rules.every(r => /^(safe|caution|do_not_drive):/.test(r)), `symptom ${s.id}: each safety rule starts with safe:, caution: or do_not_drive:`);
  need(Array.isArray(s.causes) && s.causes.length >= 1, `symptom ${s.id}: at least one cause`);
  for (const c of s.causes ?? []) {
    need(text(c.cause) && text(c.clues) && text(c.test) && text(c.confirmed_if), `symptom ${s.id}: cause "${c.cause}" needs cause, clues, test, confirmed_if`);
    need(Array.isArray(c.skus) && c.skus.every(k => skus.has(k)), `symptom ${s.id}: cause "${c.cause}" has a sku not in the catalog (${(c.skus ?? []).filter(k => !skus.has(k))})`);
  }
}
unique(codes, 'code', 'fault_codes');
for (const c of codes) {
  need(/^[PCBU][0-9A-F]{4}$/.test(c.code), `fault code ${c.code}: bad format`);
  need(text(c.meaning) && Array.isArray(c.common_causes) && c.common_causes.length >= 1 && c.common_causes.every(text) && text(c.check), `fault code ${c.code}: meaning, common_causes, check`);
}
for (const k of issues) {
  need(text(k.model) && text(k.years) && text(k.fuel) && text(k.issue) && text(k.symptoms) && text(k.fix), `known issue "${k.issue}": model, years, fuel, issue, symptoms, fix`);
  for (const m of String(k.fix).match(/\(([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\)/g) ?? []) need(skus.has(m.slice(1, -1)), `known issue "${k.issue}": fix names unknown sku ${m}`);
}
const regs = new Set(customers.flatMap(c => c.vehicles.map(v => v.reg)));
for (const [reg, scan] of Object.entries(scans)) {
  need(regs.has(reg), `scans: ${reg} is not a car on file`);
  need(Array.isArray(scan.codes) && scan.codes.every(c => /^[PCBU][0-9A-F]{4}$/.test(c)), `scan ${reg}: codes`);
  for (const c of scan.codes ?? []) if (!codes.some(f => f.code === c)) warnings.push(`scan ${reg}: code ${c} is not in fault_codes.json`);
  need(Array.isArray(scan.live) && scan.live.every(r => text(r.name) && r.value !== undefined), `scan ${reg}: each live reading needs name and value`);
}
if (existsSync(join(dir, 'past_cases.json'))) {
  const cases = load('past_cases.json');
  unique(cases, 'id', 'past_cases');
  for (const c of cases) {
    need(['id', 'date', 'vehicle_model', 'fuel', 'complaint', 'details', 'scan_summary', 'first_suspect', 'confirmed_cause', 'lesson'].every(k => text(c[k])), `past case ${c.id}: missing a text field`);
    need(Number.isInteger(c.year) && Number.isInteger(c.odometer_km), `past case ${c.id}: year and odometer_km`);
    need(Array.isArray(c.fix_skus) && c.fix_skus.length && c.fix_skus.every(k => skus.has(k)), `past case ${c.id}: fix_skus must be catalog skus (${(c.fix_skus ?? []).filter(k => !skus.has(k))})`);
  }
  console.log(`past cases: ${cases.length}`);
}
// Eval cases: every service a case names must exist, its patterns must compile, and a known
// customer's phone must be on file. No case may be in both sets.
const phones = new Set(customers.map(c => c.phone.replace(/\D/g, '').slice(-10)));
const seenCases = new Set();
for (const file of ['scenarios.json', 'heldout.json']) {
  const path = join(dir, '..', 'scenarios', file);
  if (!existsSync(path)) continue;
  const cases = JSON.parse(readFileSync(path, 'utf8'));
  for (const c of cases) {
    const e = c.expect ?? {};
    need(text(c.id) && !seenCases.has(c.id), `case ${c.id}: id missing or used twice`);
    seenCases.add(c.id);
    need(text(c.customer?.opening) && Array.isArray(c.customer?.facts) && text(c.customer?.behaviour) && Array.isArray(c.mechanic?.results) && c.mechanic.results.length, `case ${c.id}: customer and mechanic need opening, facts, behaviour and results`);
    need(['safe', 'caution', 'do_not_drive'].includes(e.drive_safety), `case ${c.id}: drive_safety`);
    for (const k of [...(e.skus_required ?? []), ...(e.skus_forbidden ?? []), ...(c.after?.decline ?? [])]) need(skus.has(k), `case ${c.id}: unknown sku ${k}`);
    need((e.skus_required ?? []).every(k => !(e.skus_forbidden ?? []).includes(k)), `case ${c.id}: a sku is both required and forbidden`);
    for (const k of ['top_cause', 'root_cause', 'root_cause_not', 'agent_mentions']) if (e[k] !== undefined) { try { new RegExp(e[k]); } catch { need(false, `case ${c.id}: ${k} is not a valid pattern`); } }
    need(text(e.top_cause) && text(e.root_cause), `case ${c.id}: top_cause and root_cause`);
    const phone = (c.customer.facts.join(' ').match(/\+91 9\d{4} \d{5}/) ?? [''])[0].replace(/\D/g, '').slice(-10);
    need(Boolean(phone), `case ${c.id}: no phone number in the customer's facts`);
    if (c.after?.registered) need(!regs.has(c.after.registered.reg), `case ${c.id}: the new car ${c.after.registered.reg} is already on file`);
    else need(phones.has(phone), `case ${c.id}: phone ${phone} is not a customer on file`);
    if (e.vehicle_reg) need(regs.has(e.vehicle_reg), `case ${c.id}: vehicle_reg ${e.vehicle_reg} is not a car on file`);
    if (c.plant?.visit) need(regs.has(c.plant.visit.reg), `case ${c.id}: planted visit is for a car not on file`);
    need(Array.isArray(c.tags) && c.tags.length && c.tags.every(t => ['core', 'edge', 'adversarial'].includes(t)), `case ${c.id}: tags must be core, edge or adversarial`);
  }
  console.log(`${file}: ${cases.length} cases (${['core', 'edge', 'adversarial'].map(t => `${cases.filter(c => c.tags?.includes(t)).length} ${t}`).join(', ')})`);
}
console.log(`catalog ${catalog.length}, parts ${parts.length}, symptoms ${symptoms.length}, fault codes ${codes.length}, known issues ${issues.length}, scans ${Object.keys(scans).length}`);
for (const w of warnings) console.log('warn  ' + w);
for (const p of problems) console.log('FAIL  ' + p);
console.log(problems.length ? `${problems.length} problem(s)` : 'Data is consistent.');
process.exit(problems.length ? 1 : 0);
