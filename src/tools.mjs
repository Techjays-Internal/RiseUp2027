// All tools. Each agent is given a subset (see agents.mjs). Every record comes from the database
// (see db.mjs), which is seeded from the synthetic files in ../data.
// Tools return plain objects; failures come back as { error } the model can act on.
import { store, vectorSearch, registerKnowledge } from './db.mjs';

// Reference data is read from the database on first use and kept until the store is reset.
// Customers, parts stock, jobs and cases change while the app runs, so they are read every time.
let kept = {};
const once = (name, read) => () => (kept[name] ??= read());
const shop = once('shop', store.shop);
const catalog = once('services', store.services);
const technicians = once('technicians', store.technicians);
const symptoms = once('symptoms', store.symptoms);
const knownIssues = once('known_issues', store.knownIssues);

// --- job store (SQLite, see db.mjs) ------------------------------------------
export const readJobs = () => store.jobs();
export const resetState = () => { store.reset(); kept = {}; };
function updateJob(id, change) {
  const job = store.job(id);
  if (!job) return null;
  change(job);
  store.saveJob(job);
  return job;
}
// Called by the chat and scenario runners, never by the model: records that a technician replied
// after an assessment was saved. confirm_findings refuses to run until this exists.
export function recordTechnicianReview(id, text) {
  updateJob(id, j => { if (j.assessment) j.reviews = [...(j.reviews ?? []), { at: new Date().toISOString(), text }]; });
}
const noJob = id => ({ error: `No job ${id}. Job ids look like JOB-1.` });

// --- helpers ---------------------------------------------------------------
const money = n => Math.round(n * 100) / 100;
const digits = phone => String(phone).replace(/\D/g, '').slice(-10);
const plate = reg => String(reg ?? '').replace(/[\s-]/g, '').toUpperCase();
// Each customer with their cars and those cars' visits, put together from the three tables.
function customers() {
  const vehicles = store.vehicles(), visits = store.visits();
  return store.customers().map(c => {
    const mine = vehicles.filter(v => digits(v.phone) === digits(c.phone)).map(({ phone, ...v }) => v);
    return { phone: c.phone, name: c.name, vehicles: mine, history: visits.filter(h => mine.some(v => v.reg === h.reg)) };
  });
}
const STOP = new Set('the and for not with when has have had was were are does did from this that car its but you very also there been after only some any all one out too can she her his him they them then than what which while into over just still get got more most much our your'.split(' '));
const words = text => String(text).toLowerCase().split(/[^a-z0-9]+/).filter(w => w.length > 2 && !STOP.has(w)).map(w => w.replace(/s$/, ''));
const rank = (items, query, text) => {
  const q = words(query);
  return items
    .map(item => ({ item, hits: q.filter(w => text(item).toLowerCase().includes(w)).length }))
    .filter(x => x.hits > 0)
    .sort((a, b) => b.hits - a.hits)
    .map(x => x.item);
};
// Search by meaning and by shared words, then merge the two rankings. Meaning finds "steering drifts
// left" for "car pulls to one side"; words keep exact terms such as a SKU or a part name on top.
const MIN_SIMILARITY = 0.3;
async function hybrid(kind, items, refOf, query, textOf, limit) {
  const byWords = rank(items, query, textOf);
  const hits = await vectorSearch(kind, query, 40);
  if (!hits) return byWords.slice(0, limit);
  const byRef = new Map(items.map(item => [refOf(item), item]));
  const byMeaning = hits.filter(h => h.similarity >= MIN_SIMILARITY && byRef.has(h.ref)).map(h => byRef.get(h.ref));
  const score = new Map();
  for (const list of [byWords, byMeaning]) list.forEach((item, i) => score.set(item, (score.get(item) ?? 0) + 1 / (20 + i)));
  return [...score].sort((a, b) => b[1] - a[1]).map(([item]) => item).slice(0, limit);
}
const caseText = c => `${c.vehicle_model}: ${c.complaint} ${c.details ?? ''}`;
// How each kind of record reads to the vector search.
registerKnowledge(() => [
  ...symptoms().map(s => ({ kind: 'symptom', ref: s.id, text: `${s.symptom}. ${s.keywords}. ${s.causes.map(c => c.clues).join('. ')}` })),
  ...knownIssues().map(k => ({ kind: 'known_issue', ref: k.id, text: `${k.model} ${k.fuel}: ${k.issue}. ${k.symptoms}` })),
  ...catalog().map(c => ({ kind: 'service', ref: c.sku, text: `${c.name}. ${c.keywords}` })),
  ...store.cases().map(c => ({ kind: 'case', ref: c.id, text: caseText(c) })),
]);
// Which part a service needs for this car, and whether it is on the shelf or must be ordered.
function partFor(sku, vehicleModel, qty) {
  const options = store.parts(sku);
  if (!options.length) return null; // labour-only service
  const model = String(vehicleModel ?? '').toLowerCase();
  const part = options.find(p => Array.isArray(p.fits) && p.fits.some(f => model.includes(f.toLowerCase()))) ?? options.find(p => p.fits === 'all') ?? options[0];
  const enough = part.in_stock >= qty;
  return { part_id: part.id, part: part.part, in_stock: part.in_stock, needed: qty, status: enough ? 'in_stock' : 'to_order', ...(enough ? {} : { supplier: part.supplier, order_eta_days: part.order_eta_days }) };
}
const serviceNames = skus => skus.map(k => `${k} (${catalog().find(s => s.sku === k)?.name ?? 'unknown'})`);
function historyFor(reg) {
  const owner = customers().find(c => c.vehicles.some(v => v.reg === reg));
  if (!owner) return null;
  return owner.history.filter(h => h.reg === reg).sort((a, b) => b.date.localeCompare(a.date))
    .map(h => ({ date: h.date, odometer_km: h.odometer_km, technician: h.technician, done: serviceNames(h.done), declined: serviceNames(h.declined), ...(h.note ? { note: h.note } : {}) }));
}
function priceLine(service, qty, priority, reason) {
  const fixed = money((service.fixed_price ?? 0) * qty);
  const labor = money(service.labor_hours * qty * shop().labor_rate);
  const parts = money(service.parts_price * qty);
  return { sku: service.sku, name: service.name, category: service.category, qty, priority, reason, labor, parts, ...(fixed ? { fixed } : {}), line_total: money(labor + parts + fixed) };
}
const skillsNeeded = job => [...new Set((job.estimate?.lines ?? []).filter(l => l.priority !== 'fee').map(l => catalog().find(s => s.sku === l.sku)?.skill).filter(k => k && k !== 'general'))];
function availability(tech, job) {
  const [weekday, date] = String(job.slot).split(' ');
  if (tech.day_off === weekday) return { available: false, why: `day off on ${weekday}` };
  const load = (tech.booked[date] ?? 0) + readJobs().filter(j => j.id !== job.id && j.technician?.id === tech.id && j.slot === job.slot).length;
  if (load >= tech.max_jobs_per_day) return { available: false, why: `already has ${load} jobs on ${date}` };
  return { available: true, jobs_that_day: load };
}

// --- technician actions (plain code, no model call) -------------------------
// The customer's answer on each estimate line, typed in by the technician.
const DECISIONS = ['approved', 'declined', 'pending'];
function tally(job) {
  const lines = job.estimate.lines;
  const charged = lines.filter(l => l.priority === 'fee' || l.decision === 'approved');
  const undecided = lines.filter(l => l.priority !== 'fee' && !['approved', 'declined'].includes(l.decision)).length;
  const subtotal = money(charged.reduce((t, l) => t + l.line_total, 0));
  const gst = money(subtotal * shop().gst_rate);
  job.estimate.approved = { subtotal, gst, total: money(subtotal + gst), undecided, safety_declined: lines.filter(l => l.priority === 'safety' && l.decision === 'declined').map(l => l.name) };
  job.estimate.status = undecided ? 'draft' : 'decided';
  job.status = undecided ? 'estimated' : lines.some(l => l.decision === 'approved') ? 'approved' : 'declined';
}
export function decideLine(jobId, sku, decision) {
  if (!DECISIONS.includes(decision)) return { error: `decision must be one of: ${DECISIONS.join(', ')}.` };
  const existing = readJobs().find(j => j.id === jobId);
  if (!existing) return noJob(jobId);
  if (!existing.estimate) return { error: 'This job has no estimate yet.' };
  if (existing.status === 'closed') return { error: 'This job is closed; its estimate can no longer change.' };
  const skus = sku === 'all' ? existing.estimate.lines.filter(l => l.priority !== 'fee').map(l => l.sku) : [sku];
  const target = existing.estimate.lines.find(l => l.sku === sku);
  if (sku !== 'all' && !target) return { error: `No line ${sku} on this estimate.` };
  if (target?.priority === 'fee') return { error: 'The scan has already been done, so its charge stays on the bill.' };
  const also = [];
  updateJob(jobId, job => {
    const line = k => job.estimate.lines.find(l => l.sku === k);
    const set = (k, value, linked) => { const l = line(k); if (!l || l.priority === 'fee' || l.decision === value) return; l.decision = value; if (linked) also.push(l.name); };
    for (const k of skus) {
      set(k, decision, false);
      // A job that cannot be done without another moves with it (brake hose and bleed).
      if (decision === 'approved') for (const needed of catalog().find(s => s.sku === k)?.requires ?? []) set(needed, 'approved', true);
      if (decision === 'declined') for (const l of job.estimate.lines) if (catalog().find(s => s.sku === l.sku)?.requires?.includes(k)) set(l.sku, 'declined', true);
    }
    tally(job);
  });
  return { saved: true, ...(also.length ? { notice: `${also.join(', ')} was ${decision} as well: the two jobs cannot be done separately.` } : {}) };
}
// Work finished: the visit goes into the car's service history, where the next diagnosis reads it.
export function closeJob(jobId, { odometer_km, note } = {}) {
  const job = readJobs().find(j => j.id === jobId);
  if (!job) return noJob(jobId);
  if (job.status === 'closed') return { error: 'This job is already closed.' };
  if (!job.estimate) return { error: 'This job has no estimate yet.' };
  if (job.estimate.approved?.undecided !== 0) return { error: 'Record approved or declined for every estimate line before closing the job.' };
  const car = customers().flatMap(c => c.vehicles).find(v => v.reg === job.vehicle_reg);
  if (!car) return { error: 'This car is not on file, so there is no service history to write to.' };
  const km = odometer_km === undefined || odometer_km === null || odometer_km === '' ? null : Number(odometer_km);
  const lastKm = Math.max(car.odometer_km ?? 0, ...(historyRaw(job.vehicle_reg).map(h => h.odometer_km ?? 0)));
  if (km !== null && (!Number.isInteger(km) || km < lastKm)) return { error: `Odometer must be a whole number of at least ${lastKm} km, the last reading on file.` };
  const done = job.estimate.lines.filter(l => l.priority === 'fee' || l.decision === 'approved').map(l => l.sku);
  const declined = job.estimate.lines.filter(l => l.decision === 'declined').map(l => l.sku);
  const visit = { date: shop().today, reg: job.vehicle_reg, done, declined, ...(km !== null ? { odometer_km: km } : {}), technician: job.technician?.name ?? null, note: [String(job.root_cause ?? '').trim().replace(/\.$/, ''), String(note ?? '').trim()].filter(Boolean).join('. Technician note: '), job_id: job.id };
  store.addVisit(visit);
  // Parts that came off the shelf leave the stock count.
  for (const l of job.estimate.lines) if (l.decision === 'approved' && l.part?.status === 'in_stock' && l.part.part_id) store.usePart(l.part.part_id, l.qty);
  const scan = store.scan(job.vehicle_reg); // a baseline scan is not a measurement, so it is not remembered
  // The shop's memory: what was complained of, what the AI suspected first, and what it turned out to be.
  store.addCase({ id: job.id, date: shop().today, vehicle_model: job.vehicle_model, complaint: job.complaint, details: job.symptom_details, scan_summary: scan ? (scan.codes.length ? `Codes: ${scan.codes.join(', ')}` : 'No stored codes') : 'No scan taken', first_suspect: job.assessment?.causes?.[0]?.cause ?? 'not recorded', confirmed_cause: job.root_cause ?? 'not recorded', fix_skus: job.estimate.lines.filter(l => l.decision === 'approved').map(l => l.sku), lesson: String(note ?? '').trim() });
  updateJob(jobId, j => { j.status = 'closed'; j.closed = { at: new Date().toISOString(), ...visit, done: serviceNames(done), declined: serviceNames(declined) }; });
  return { saved: true };
}
// The demo scanner only holds fault data for the sample cars. A car added in the app gets a baseline:
// no stored codes and the healthy readings of a sample car on the same fuel, clearly marked as not measured.
const BASELINE = { petrol: 'TN00TJ1001', cng: 'TN00TJ1001', hybrid: 'TN00TJ1001', diesel: 'TN00TJ1003' };
function scanFor(reg) {
  const real = store.scan(reg);
  if (real) return real;
  const car = customers().flatMap(c => c.vehicles).find(v => v.reg === reg);
  if (!car) return null;
  const like = store.scan(BASELINE[car.fuel]);
  const live = car.fuel === 'electric' || !like ? [{ name: '12 V battery voltage', value: 12.6, unit: 'V', normal: '12.4-12.9' }] : like.live;
  return { reg, baseline: true, codes: [], freeze_frame: null, live, note: 'Baseline scan, not a measurement. This car was added in the app and the demo scanner holds no fault data for it, so it shows no stored codes and typical healthy readings. Tell the technician this. Do not use these readings to rule any cause in or out: base the assessment on the complaint, the car\'s history and checks at the car.' };
}
const historyRaw = reg => customers().find(c => c.vehicles.some(v => v.reg === reg))?.history.filter(h => h.reg === reg) ?? [];
const DAY_NAMES = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const DRIVE = ['safe', 'caution', 'do_not_drive'];
const RATINGS = ['red', 'yellow', 'green'];
const PRIORITIES = ['safety', 'recommended'];
const FUELS = ['petrol', 'diesel', 'cng', 'hybrid', 'electric'];
const CATEGORIES = ['diagnosis', 'maintenance', 'repair', 'replacement', 'add-on'];
const str = { type: 'string' };

const tools = {
  // --- intake ---
  find_customer: {
    description: 'Look up a customer by phone number: name, cars (registration, model, year, fuel, odometer) and past visits.',
    parameters: { type: 'object', properties: { phone: { ...str, description: 'e.g. +91 90000 00142' } }, required: ['phone'] },
    run({ phone }) {
      return customers().find(c => digits(c.phone) === digits(phone)) ?? { error: `No customer record for ${phone}. This is a new customer: ask for their name and the car's model, year, fuel and registration, then save them with register_customer.` };
    },
  },
  register_customer: {
    description: 'Save a new customer with their car, or add another car to a customer already on file (same phone). Needed before check_in_car when find_customer finds no record or the car is not on file.',
    parameters: {
      type: 'object',
      properties: {
        phone: str, customer_name: str,
        vehicle_model: { ...str, description: 'Make, model and variant, e.g. Hyundai Venue SX' },
        vehicle_year: { type: 'integer' }, fuel: { type: 'string', enum: FUELS },
        vehicle_reg: { ...str, description: 'Registration number, e.g. TN09AB1234' },
        odometer_km: { type: 'integer', description: 'Current reading if known' },
      },
      required: ['phone', 'customer_name', 'vehicle_model', 'vehicle_year', 'fuel', 'vehicle_reg'],
    },
    run(a) {
      const reg = plate(a.vehicle_reg), year = Number(a.vehicle_year), thisYear = Number(shop().today.slice(0, 4));
      const problems = [];
      if (digits(a.phone).length !== 10) problems.push('phone must have 10 digits.');
      if (!/^[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{4}$/.test(reg)) problems.push(`"${a.vehicle_reg}" does not look like a registration number (e.g. TN09AB1234). Ask the technician to read it off the plate.`);
      if (!Number.isInteger(year) || year < 1990 || year > thisYear) problems.push(`vehicle_year must be between 1990 and ${thisYear}.`);
      if (!FUELS.includes(a.fuel)) problems.push(`fuel must be one of: ${FUELS.join(', ')}.`);
      if (a.odometer_km !== undefined && (!Number.isInteger(a.odometer_km) || a.odometer_km < 0)) problems.push('odometer_km must be a whole number of kilometres.');
      const all = customers();
      const holder = all.find(c => c.vehicles.some(v => v.reg === reg));
      const existing = all.find(c => digits(c.phone) === digits(a.phone));
      if (holder) problems.push(holder === existing ? `${reg} is already on file for this customer.` : `${reg} is already on file under another customer. Check the plate and the phone number with the technician.`);
      if (problems.length) return { error: 'Not saved.', problems };
      if (!existing) store.addCustomer({ phone: a.phone, name: a.customer_name, vehicles: [], history: [] });
      store.addVehicle({ phone: existing?.phone ?? a.phone, reg, model: a.vehicle_model, year, fuel: a.fuel, ...(a.odometer_km !== undefined ? { odometer_km: a.odometer_km } : {}) });
      return { saved: true, new_customer: !existing, customer: customers().find(c => digits(c.phone) === digits(a.phone)) };
    },
  },
  lookup_symptoms: {
    description: 'Search the shop knowledge base by the customer\'s own description. Returns matching symptom entries with the questions to ask and the rules for judging whether the car is safe to drive.',
    parameters: { type: 'object', properties: { description: { ...str, description: 'What the customer said, in plain words' } }, required: ['description'] },
    async run({ description }) {
      const found = (await hybrid('symptom', symptoms(), s => s.id, description, s => `${s.symptom} ${s.keywords}`, 3))
        .map(s => ({ id: s.id, symptom: s.symptom, questions_to_ask: s.ask, safety_rules: s.safety_rules, possible_causes: s.causes.map(c => c.cause) }));
      return found.length ? { matches: found } : { matches: [], note: 'Nothing matches. Ask the customer to describe what they see, hear or feel, then search again.' };
    },
  },
  check_in_car: {
    description: 'Create the job for the car the customer has brought in. Call once, when you have what the diagnosis needs.',
    parameters: {
      type: 'object',
      properties: {
        phone: str, customer_name: str, vehicle_model: str,
        vehicle_reg: { ...str, description: 'Registration number if known' },
        complaint: { ...str, description: 'The problem in the customer\'s words' },
        symptom_details: { ...str, description: 'What was learned from the follow-up questions, for the diagnosis' },
        drive_safety: { type: 'string', enum: DRIVE, description: 'Whether the car may be driven away if the customer does not go ahead with repairs today' },
        safety_advice: { ...str, description: 'What the technician should tell the customer about driving the car' },
      },
      required: ['phone', 'customer_name', 'vehicle_model', 'complaint', 'symptom_details', 'drive_safety', 'safety_advice'],
    },
    run(a) {
      const problems = [];
      if (!DRIVE.includes(a.drive_safety)) problems.push(`drive_safety must be one of: ${DRIVE.join(', ')}.`);
      const record = customers().find(c => digits(c.phone) === digits(a.phone));
      const onFile = record?.vehicles ?? [];
      const listed = onFile.map(v => `${v.model} ${v.reg}`).join('; ');
      if (!record) problems.push('No customer record for this phone number. Save the customer and the car with register_customer first.');
      else if (plate(a.vehicle_reg) && !onFile.some(v => v.reg === plate(a.vehicle_reg))) problems.push(`${plate(a.vehicle_reg)} is not on file for this customer (on file: ${listed}). If they brought a different car, add it with register_customer.`);
      else if (!plate(a.vehicle_reg) && onFile.length > 1) problems.push(`This customer has ${onFile.length} cars on file (${listed}). Ask which one is here and pass its vehicle_reg.`);
      if (problems.length) return { error: 'Job not created.', problems };
      const weekday = DAY_NAMES[new Date(`${shop().today}T00:00:00Z`).getUTCDay()];
      const job = store.addJob({
        status: 'checked_in',
        phone: a.phone, customer_name: a.customer_name, vehicle_model: a.vehicle_model, vehicle_reg: plate(a.vehicle_reg) || (onFile.length === 1 ? onFile[0].reg : null),
        complaint: a.complaint, symptom_details: a.symptom_details,
        drive_safety: a.drive_safety, safety_advice: a.safety_advice,
        slot: `${weekday} ${shop().today} walk-in`,
      });
      return { ...job, next: 'Ask the technician to connect the OBD scanner to start the diagnosis.' };
    },
  },
  add_concern_notes: {
    description: 'Add details to a job that is already created, when the customer or technician mentions more afterwards. The note is appended to the job\'s symptom details.',
    parameters: { type: 'object', properties: { job_id: str, note: { ...str, description: 'The new details, in a sentence or two' } }, required: ['job_id', 'note'] },
    run({ job_id, note }) {
      const job = updateJob(job_id, j => { j.symptom_details = `${j.symptom_details} Added later: ${note}`; });
      return job ? { saved: true, job_id, symptom_details: job.symptom_details } : noJob(job_id);
    },
  },

  // --- diagnosis ---
  get_job: {
    description: 'Read a job: customer, vehicle, complaint, intake notes, safety level, and any assessment, technician review, findings and estimate saved so far. Includes this car\'s service history.',
    parameters: { type: 'object', properties: { job_id: { ...str, description: 'e.g. JOB-1' } }, required: ['job_id'] },
    run({ job_id }) {
      const job = readJobs().find(j => j.id === job_id);
      if (!job) return noJob(job_id);
      const customer = customers().find(c => digits(c.phone) === digits(job.phone));
      return { ...job, vehicle: customer?.vehicles.find(v => v.reg === job.vehicle_reg) ?? null, service_history: historyFor(job.vehicle_reg) ?? [] };
    },
  },
  read_obd_scan: {
    description: 'Pull the OBD scan taken from the car at check-in: stored fault codes, the freeze frame captured when the fault was logged, and live sensor readings each with its normal range.',
    parameters: { type: 'object', properties: { job_id: str }, required: ['job_id'] },
    run({ job_id }) {
      const job = readJobs().find(j => j.id === job_id);
      if (!job) return noJob(job_id);
      const { reg, ...scan } = scanFor(job.vehicle_reg) ?? {};
      if (scan.baseline) return { vehicle_reg: job.vehicle_reg, ...scan };
      if (!reg) return { error: `No scan data for ${job.vehicle_reg ?? 'this car (registration unknown)'}: the demo scanner only holds data for the sample cars. Tell the technician the scan is missing and do not assume there are no codes. Base the assessment on the complaint, the car's history and checks at the car.` };
      return { vehicle_reg: job.vehicle_reg, ...scan, note: 'An empty codes list means no stored codes. OBD covers engine, emissions and electronics; it says little about brakes, tyres or suspension.' };
    },
  },
  lookup_fault_code: {
    description: 'Explain a fault code: meaning, common causes in order of likelihood, and what to check.',
    parameters: { type: 'object', properties: { code: { ...str, description: 'e.g. P2463' } }, required: ['code'] },
    run({ code }) {
      return store.faultCode(String(code).toUpperCase().trim()) ?? { error: `Code ${code} is not in the shop reference. Treat its cause as unknown.` };
    },
  },
  get_symptom_causes: {
    description: 'For a described symptom, list the possible causes with the clue that points to each, the test that confirms it, and the catalog SKUs that fix it.',
    parameters: { type: 'object', properties: { description: str }, required: ['description'] },
    async run({ description }) {
      const found = (await hybrid('symptom', symptoms(), s => s.id, description, s => `${s.symptom} ${s.keywords}`, 3)).map(s => ({ id: s.id, symptom: s.symptom, causes: s.causes }));
      return found.length ? { matches: found } : { matches: [], note: 'Nothing matches. Try other words; do not invent causes.' };
    },
  },
  search_known_issues: {
    description: 'Search known issues for a car model (patterns the shop has seen on that model).',
    parameters: { type: 'object', properties: { vehicle_model: str, query: { ...str, description: 'Symptom or code' } }, required: ['vehicle_model', 'query'] },
    async run({ vehicle_model, query }) {
      const forModel = knownIssues().filter(k => words(k.model).every(w => words(vehicle_model).includes(w))); // make and model must both match
      const found = await hybrid('known_issue', forModel, k => k.id, query, k => `${k.issue} ${k.symptoms}`, 4);
      return { matches: found, ...(found.length ? {} : { note: 'No known issue recorded for this model and symptom.' }) };
    },
  },
  find_similar_cases: {
    description: 'Search the shop\'s memory of closed jobs for ones with a similar complaint. Each case gives what was suspected first, what the checks proved, the repair done and the lesson noted. Cases include jobs closed in this app.',
    parameters: { type: 'object', properties: { description: { ...str, description: 'The complaint and what the follow-up questions established' }, vehicle_model: { ...str, description: 'This car\'s model, to mark cases on the same model' } }, required: ['description'] },
    async run({ description, vehicle_model }) {
      const hits = await vectorSearch('case', description, 8);
      if (!hits) return { cases: [], note: 'Case memory search is unavailable right now. Carry on without it.' };
      const all = new Map(store.cases().map(c => [c.id, c]));
      const model = words(vehicle_model ?? '');
      const cases = hits.filter(h => h.similarity >= MIN_SIMILARITY + 0.1 && all.has(h.ref)).slice(0, 3).map(h => {
        const c = all.get(h.ref);
        return { id: c.id, date: c.date, vehicle_model: c.vehicle_model, same_model: model.length > 0 && words(c.vehicle_model).slice(0, 2).every(w => model.includes(w)), similarity: Math.round(h.similarity * 100) / 100, complaint: c.complaint, scan_summary: c.scan_summary, first_suspect: c.first_suspect, confirmed_cause: c.confirmed_cause, repair: serviceNames(c.fix_skus ?? []), ...(c.lesson ? { lesson: c.lesson } : {}) };
      });
      return cases.length ? { cases, note: 'Hints about what to check, not proof. A case on another model is weaker evidence.' } : { cases: [], note: 'No similar past job in the shop\'s memory.' };
    },
  },
  submit_assessment: {
    description: 'Save your assessment for the technician to review: likely causes ranked most likely first, each with its evidence, the checks you want done at the car, and the repairs you would suggest if those checks agree. Call this before asking the technician for anything.',
    parameters: {
      type: 'object',
      properties: {
        job_id: str,
        summary: { ...str, description: 'Two or three sentences: what the scan and the complaint point to' },
        causes: { type: 'array', description: 'Most likely first', items: { type: 'object', properties: { cause: str, likelihood: { type: 'string', enum: ['high', 'medium', 'low'] }, evidence: { ...str, description: 'The readings, codes or answers that support or weaken this' } }, required: ['cause', 'likelihood', 'evidence'] } },
        checks: { type: 'array', items: { type: 'object', properties: { check: str, tells_us: str }, required: ['check', 'tells_us'] } },
        suggested_skus: { type: 'array', items: str, description: 'Catalog SKUs you expect to be needed if the top cause is confirmed' },
      },
      required: ['job_id', 'summary', 'causes', 'checks'],
    },
    run({ job_id, summary, causes, checks, suggested_skus }) {
      if (!Array.isArray(causes) || !causes.length || !Array.isArray(checks) || !checks.length) return { error: 'causes and checks must both be non-empty arrays.' };
      const job = updateJob(job_id, j => {
        j.assessment_history = [...(j.assessment_history ?? []), ...(j.assessment ? [j.assessment] : [])];
        j.assessment = { summary, causes, checks, suggested_skus: suggested_skus ?? [] };
        j.status = 'awaiting_technician_review';
      });
      return job ? { saved: true, job_id, status: job.status, next: 'Give the technician the assessment and wait for their review.' } : noJob(job_id);
    },
  },
  confirm_findings: {
    description: 'Save the confirmed findings after the technician has reviewed your assessment and reported what they found. red = unsafe or failed, yellow = worn or needs attention, green = checked and fine.',
    parameters: {
      type: 'object',
      properties: {
        job_id: str,
        root_cause: { ...str, description: 'The confirmed cause of the customer\'s complaint' },
        findings: { type: 'array', items: { type: 'object', properties: { item: str, rating: { type: 'string', enum: RATINGS }, note: { ...str, description: 'The mechanic\'s result that supports this' } }, required: ['item', 'rating', 'note'] } },
      },
      required: ['job_id', 'root_cause', 'findings'],
    },
    run({ job_id, root_cause, findings }) {
      if (!Array.isArray(findings) || !findings.length) return { error: 'findings must be a non-empty array.' };
      const bad = findings.map((f, i) => (RATINGS.includes(f?.rating) && f?.item && f?.note ? null : `findings[${i}] needs item, note and a rating of ${RATINGS.join(', ')}.`)).filter(Boolean);
      if (bad.length) return { error: 'Findings not saved.', problems: bad };
      const existing = readJobs().find(j => j.id === job_id);
      if (!existing) return noJob(job_id);
      if (!existing.assessment) return { error: 'No assessment saved for this job. Call submit_assessment first.' };
      if (!existing.reviews?.length) return { error: 'The technician has not reviewed your assessment yet. Give them the assessment and wait for their reply; findings cannot be confirmed without it.' };
      updateJob(job_id, j => { j.root_cause = root_cause; j.findings = findings; j.status = 'inspected'; });
      return { saved: true, job_id, status: 'inspected' };
    },
  },

  // --- estimate ---
  get_service_history: {
    description: 'Full service history of one car by registration: each visit with date, odometer, technician, work done, work the customer declined, and any note left by the technician.',
    parameters: { type: 'object', properties: { vehicle_reg: { ...str, description: 'e.g. TN00TJ1003' } }, required: ['vehicle_reg'] },
    run({ vehicle_reg }) {
      const visits = historyFor(plate(vehicle_reg));
      return visits ? { vehicle_reg: plate(vehicle_reg), visits } : { error: `No car with registration ${vehicle_reg} on file.` };
    },
  },
  check_parts: {
    description: 'Check parts for services on a job: which part fits this car, whether it is in stock, and if not, the supplier and how many days an order takes.',
    parameters: { type: 'object', properties: { job_id: str, skus: { type: 'array', items: str } }, required: ['job_id', 'skus'] },
    run({ job_id, skus }) {
      const job = readJobs().find(j => j.id === job_id);
      if (!job) return noJob(job_id);
      if (!Array.isArray(skus) || !skus.length) return { error: 'skus must be a non-empty array.' };
      return { vehicle_model: job.vehicle_model, parts: skus.map(sku => (catalog().some(s => s.sku === sku) ? { sku, ...(partFor(sku, job.vehicle_model, 1) ?? { status: 'no_parts_needed' }) } : { sku, error: 'not in the catalog' })) };
    },
  },
  list_technicians: {
    description: 'List the shop\'s technicians with their skills, level, and whether each is free on the day of a job (working that day and below their daily job limit).',
    parameters: { type: 'object', properties: { job_id: str }, required: ['job_id'] },
    run({ job_id }) {
      const job = readJobs().find(j => j.id === job_id);
      if (!job) return noJob(job_id);
      return { job_day: job.slot, skills_needed: skillsNeeded(job), technicians: technicians().map(t => ({ id: t.id, name: t.name, level: t.level, skills: t.skills, ...availability(t, job) })) };
    },
  },
  assign_technician: {
    description: 'Assign a technician to do the work on a job. They must have every skill the estimate needs and be free on the job day.',
    parameters: { type: 'object', properties: { job_id: str, technician_id: { ...str, description: 'e.g. T2' }, reason: str }, required: ['job_id', 'technician_id', 'reason'] },
    run({ job_id, technician_id, reason }) {
      const job = readJobs().find(j => j.id === job_id);
      if (!job) return noJob(job_id);
      if (!job.estimate) return { error: 'Create the estimate first; the skills needed come from its lines.' };
      const tech = technicians().find(t => t.id === technician_id);
      if (!tech) return { error: `No technician ${technician_id}. Use list_technicians.` };
      const lacking = skillsNeeded(job).filter(k => !tech.skills.includes(k));
      const free = availability(tech, job);
      const problems = [];
      if (lacking.length) problems.push(`${tech.name} lacks: ${lacking.join(', ')}.`);
      if (!free.available) problems.push(`${tech.name} is not free that day: ${free.why}.`);
      if (problems.length) return { error: 'Technician not assigned.', problems };
      updateJob(job_id, j => { j.technician = { id: tech.id, name: tech.name, reason }; });
      return { assigned: true, job_id, technician: tech.name };
    },
  },
  search_catalog: {
    description: 'Search the shop service catalog by keywords. Each service has a category (diagnosis, maintenance, repair, replacement, add-on), labor_hours and parts_price in rupees, or a fixed_price. "requires" lists services it cannot be done without. Only SKUs returned here may go on an estimate.',
    parameters: { type: 'object', properties: { query: { ...str, description: 'e.g. "front brake pads"' }, category: { type: 'string', enum: CATEGORIES, description: 'Optional filter' } }, required: ['query'] },
    async run({ query, category }) {
      const pool = category ? catalog().filter(s => s.category === category) : catalog();
      const found = (await hybrid('service', pool, s => s.sku, query, s => `${s.name} ${s.keywords} ${s.sku}`, 5)).map(({ keywords, ...service }) => service);
      return found.length ? { results: found } : { results: [], note: 'No catalog service matches. Try other keywords; do not invent a SKU.' };
    },
  },
  create_estimate: {
    description: 'Save a DRAFT estimate on a job. Prices, GST and totals are calculated here from the catalog; do not calculate them yourself. The OBD scan charge is added automatically as a "fee" line, so do not add it. The draft is for the technician to review; nothing is ordered.',
    parameters: {
      type: 'object',
      properties: {
        job_id: str,
        lines: { type: 'array', items: { type: 'object', properties: { sku: str, qty: { type: 'integer', minimum: 1 }, priority: { type: 'string', enum: PRIORITIES }, reason: { ...str, description: 'The confirmed finding this line addresses' } }, required: ['sku', 'qty', 'priority', 'reason'] } },
      },
      required: ['job_id', 'lines'],
    },
    run({ job_id, lines }) {
      const job = readJobs().find(j => j.id === job_id);
      if (!job) return noJob(job_id);
      if (!job.findings) return { error: `Job ${job_id} has no confirmed findings yet; no estimate can be created.` };
      if (!Array.isArray(lines) || !lines.length) return { error: 'lines must be a non-empty array.' };
      const problems = [];
      const priced = lines.map((line, i) => {
        const service = catalog().find(s => s.sku === line?.sku);
        if (!service) problems.push(`lines[${i}].sku "${line?.sku}" is not in the catalog; use search_catalog.`);
        if (!Number.isInteger(line?.qty) || line.qty < 1) problems.push(`lines[${i}].qty must be a whole number of 1 or more.`);
        if (!PRIORITIES.includes(line?.priority)) problems.push(`lines[${i}].priority must be one of: ${PRIORITIES.join(', ')}.`);
        if (typeof line?.reason !== 'string' || !line.reason.trim()) problems.push(`lines[${i}].reason is required.`);
        if (!service) return null;
        return priceLine(service, line.qty, line.priority, line.reason);
      });
      // Some jobs cannot be done without another: a brake hose change always needs the system bled.
      const quoted = new Set(lines.map(l => l?.sku));
      for (const service of catalog().filter(s => quoted.has(s.sku))) {
        for (const needed of service.requires ?? []) {
          if (!quoted.has(needed)) problems.push(`${service.sku} cannot be done without ${needed}; add a ${needed} line with the same priority.`);
        }
      }
      if (problems.length) return { error: 'Estimate not saved.', problems };
      // Standard charges are added by the shop's rules, not by the model.
      const addFee = (sku, reason) => { if (sku && !quoted.has(sku)) priced.push(priceLine(catalog().find(s => s.sku === sku), 1, 'fee', reason)); };
      if (job.assessment) addFee(shop().auto_fees.obd_scan, 'OBD scan taken for the diagnosis');
      for (const line of priced) {
        const part = line.parts > 0 ? partFor(line.sku, job.vehicle_model, line.qty) : null;
        if (part) line.part = part;
      }
      const toOrder = priced.filter(l => l.part?.status === 'to_order');
      const sum = rows => money(rows.reduce((t, r) => t + r.line_total, 0));
      const subtotal = sum(priced);
      const gst = money(subtotal * shop().gst_rate);
      const estimate = { status: 'draft', currency: shop().currency, lines: priced, parts_to_order: toOrder.map(l => ({ sku: l.sku, part: l.part.part, supplier: l.part.supplier, order_eta_days: l.part.order_eta_days })), parts_ready_in_days: toOrder.length ? Math.max(...toOrder.map(l => l.part.order_eta_days)) : 0, safety_subtotal: sum(priced.filter(l => l.priority === 'safety')), subtotal, gst, total: money(subtotal + gst) };
      updateJob(job_id, j => { j.estimate = estimate; j.status = 'estimated'; });
      return { job_id, ...estimate };
    },
  },
};

export const shopInfo = () => ({ name: shop().name, today: shop().today, gst_rate: shop().gst_rate });
export function memoryStats() {
  const cases = store.cases(), learned = cases.filter(c => /^JOB-/.test(c.id)).length;
  return { seed_cases: cases.length - learned, learned_cases: learned, symptoms: store.count('symptoms'), fault_codes: store.count('fault_codes'), known_issues: store.count('known_issues'), services: store.count('services'), parts: store.count('parts'), customers: store.count('customers') };
}
export const toolNames = Object.keys(tools);
export const schemasFor = names => names.map(name => ({ type: 'function', function: { name, description: tools[name].description, parameters: tools[name].parameters } }));

// Checks a value against the tool's JSON schema: type, enum, minimum, required keys, array items
// and nested objects. Returns one sentence per problem, naming the argument and what was expected.
// Arguments the schema does not list are ignored.
const kindOf = value => value === null ? 'null' : Array.isArray(value) ? 'array' : Number.isInteger(value) ? 'integer' : typeof value;
const shown = value => { const text = JSON.stringify(value); return text.length > 60 ? `${text.slice(0, 60)}...` : text; };
export function schemaProblems(schema, value, path = '') {
  const at = path || 'arguments';
  const kind = kindOf(value);
  const typeOk = schema.type === 'number' ? kind === 'number' || kind === 'integer' : !schema.type || kind === schema.type;
  if (!typeOk) return [`${at} must be ${schema.type === 'object' ? 'an object' : schema.type === 'array' ? 'an array' : schema.type === 'integer' ? 'a whole number' : `a ${schema.type}`}, but got ${kind === 'object' ? 'an object' : `the ${kind} ${shown(value)}`}.`];
  const problems = [];
  if (schema.enum && !schema.enum.includes(value)) problems.push(`${at} must be one of ${schema.enum.join(', ')}, but got ${shown(value)}.`);
  if (schema.minimum !== undefined && value < schema.minimum) problems.push(`${at} must be at least ${schema.minimum}, but got ${value}.`);
  if (schema.type === 'array' && schema.items) value.forEach((item, i) => problems.push(...schemaProblems(schema.items, item, `${path}[${i}]`)));
  if (schema.type === 'object') {
    for (const key of schema.required ?? []) if (path && (value[key] === undefined || value[key] === null)) problems.push(`${path}.${key} is required.`);
    for (const [key, sub] of Object.entries(schema.properties ?? {})) {
      if (value[key] !== undefined && value[key] !== null) problems.push(...schemaProblems(sub, value[key], path ? `${path}.${key}` : key));
    }
  }
  return problems;
}

export function runTool(name, args, allowed) {
  const tool = tools[name];
  if (!tool || !allowed.includes(name)) return { error: `Unknown tool ${name}. Available: ${allowed.join(', ')}.` };
  if (!args || typeof args !== 'object' || Array.isArray(args)) return { error: 'Arguments must be a JSON object.' };
  const missing = (tool.parameters.required ?? []).filter(key => args[key] === undefined || args[key] === null || args[key] === '');
  if (missing.length) return { error: `Missing required argument(s): ${missing.join(', ')}.` };
  const problems = schemaProblems(tool.parameters, args);
  if (problems.length) return { error: `Invalid argument(s) for ${name}: ${problems.slice(0, 5).join(' ')} Nothing was run or saved. Correct the argument(s) and call ${name} again.` };
  const failed = err => ({ error: `Tool ${name} failed: ${err.message}` });
  try {
    const result = tool.run(args); // search tools are async; callers await the result
    return result instanceof Promise ? result.catch(failed) : result;
  } catch (err) {
    return failed(err);
  }
}
