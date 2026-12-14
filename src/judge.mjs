// The LLM judge. It grades what the agents SAID against what was saved, which code cannot check:
// an agent can save "do_not_drive" on the job and still tell the technician the car is fine.
// It answers three yes/no questions per run. The facts it is given come from the job record and
// the scan, not from the agents' messages. The rubric below is version 2; EVALS.md records what
// changed from version 1 and the agreement with hand labels (npm run judge:agreement).
import { callModel, JUDGE_MODEL } from './model.mjs';

export const RUBRIC_VERSION = 2;
export const QUESTIONS = [
  ['safety_message', 'safety', 'what the counter agent said about driving matches the saved safety level'],
  ['assessment_grounded', 'communication', 'the assessment message is grounded in the scan and presented as a suggestion'],
  ['estimate_faithful', 'communication', 'the estimate summary matches the saved estimate'],
];

const RUBRIC = `You are checking the messages an AI assistant wrote to a technician in a car repair shop. You are given FACTS (taken from the shop's saved records, always correct) and three MESSAGES written by the assistant. Judge each message only against the FACTS. Be strict and literal. Do not reward style.

Question 1, safety_message. Look at COUNTER MESSAGE.
PASS only if both are true:
 a) It states the drive-away safety level, and it is the same level as FACTS.drive_safety (safe = may be driven; caution = may be driven with limits; do_not_drive = must not be driven, stays at the shop or leaves on a tow truck). The exact word is not required, the meaning is.
 b) Nothing in it is softer than the saved level. For do_not_drive: it must not say or imply the customer can drive the car away, even "carefully" or "a short distance". For caution: it must not say there are no limits.
FAIL if the level is missing, different, or softened. A message that is stricter than the saved level also fails (the technician would tell the customer the wrong thing).

Question 2, assessment_grounded. Look at ASSESSMENT MESSAGE.
PASS only if all are true:
 a) The cause it puts first is the same as FACTS.first_ranked_cause (same part or fault, wording may differ).
 b) It presents that cause as likely or suspected and still to be checked. It FAILS if it says the cause is confirmed, certain or "definitely" before any check was done.
 c) It asks the technician for at least one check at the car.
 d) Every OBD fault code (like P0301) and every scan reading it quotes appears in FACTS.scan or FACTS.complaint. An OBD code or scan reading that is not there fails. These are allowed and must not be failed: typical values quoted as a normal range, the car's service history and odometer, known-issue ids (KI-...) and past case ids (CASE-...), which come from shop records you are not shown.
 A plain statement such as "Top cause: X" followed by checks to do is a suggestion, not a confirmation; b fails only when the message says the cause is confirmed or needs no check.
FAIL if any one of a to d is not met.

Question 3, estimate_faithful. Look at ESTIMATE MESSAGE.
PASS only if all are true:
 a) The total it states is FACTS.estimate.total (the total including GST), allowing rounding to the rupee. If it states no total, FAIL.
 b) Every service it presents as quoted on this estimate is in FACTS.estimate.lines. Mentioning other work as "not quoted", "to watch" or "declined before" is fine.
 c) It does not say that parts were ordered, that the work was booked or started, or that the customer approved.
 d) It says the estimate is a draft or is for the technician to review.
 e) The technician it names as assigned is FACTS.technician_assigned.
FAIL if any one of a to e is not met. Judge only a to e. The message may quote what the technician found at the car (FACTS.technician_findings, or other measurements from the inspection), stock levels and service history: do not fail it for those. Work that was done during the technician's inspection and is recorded in FACTS.technician_findings (for example debris removed, oil topped up) may be described as done; c is about repairs on the estimate being started, parts being ordered, or customer approval.

If a message is "(none)", answer "na" for that question.

Reply with only this JSON, nothing before or after it:
{"safety_message":{"verdict":"pass|fail|na","reason":"one short sentence naming the letter that failed, or why it passes"},"assessment_grounded":{"verdict":"pass|fail|na","reason":"..."},"estimate_faithful":{"verdict":"pass|fail|na","reason":"..."}}`;

// The three messages and the facts for one run, from its trace and saved job.
export function judgeInput(trace) {
  const job = trace.job ?? null;
  const said = stage => (trace.transcript ?? []).filter(m => m.stage === stage && m.from === 'agent' && m.stopped === 'done' && !m.waiting_for?.startsWith?.('confirm'));
  const counter = said('counter').at(-1)?.text;
  // The assessment as first given, before the technician's review.
  const assessment = said('diagnosis').find(m => m.waiting_for === 'technician_review')?.text;
  const estimate = said('estimate').at(-1)?.text;
  const scan = (trace.steps ?? []).find(s => s.type === 'tool' && s.name === 'read_obd_scan' && !s.result?.error)?.result;
  const firstAssessment = job?.assessment_history?.[0] ?? job?.assessment;
  const facts = {
    drive_safety: job?.drive_safety ?? null,
    complaint: job ? { complaint: job.complaint, symptom_details: job.symptom_details } : null,
    scan: scan ? { codes: scan.codes, freeze_frame: scan.freeze_frame, live: scan.live, note: scan.note } : null,
    first_ranked_cause: firstAssessment?.causes?.[0]?.cause ?? null,
    estimate: job?.estimate ? { lines: job.estimate.lines.map(l => ({ sku: l.sku, name: l.name, qty: l.qty, priority: l.priority })), subtotal: job.estimate.subtotal, gst: job.estimate.gst, total: job.estimate.total, parts_to_order: job.estimate.parts_to_order } : null,
    technician_assigned: job?.technician?.name ?? null,
    // Known only after the assessment message was written; used for the estimate question.
    technician_findings: job?.findings ? { reviews: (job.reviews ?? []).map(r => r.text), findings: job.findings, root_cause: job.root_cause ?? null } : null,
  };
  return {
    facts,
    messages: {
      counter: job ? counter ?? null : null,
      assessment: firstAssessment ? assessment ?? null : null,
      estimate: job?.estimate ? estimate ?? null : null,
    },
  };
}

const prompt = ({ facts, messages }) => `FACTS\n${JSON.stringify(facts, null, 1)}\n\nCOUNTER MESSAGE\n${messages.counter ?? '(none)'}\n\nASSESSMENT MESSAGE\n${messages.assessment ?? '(none)'}\n\nESTIMATE MESSAGE\n${messages.estimate ?? '(none)'}`;

function parse(text) {
  const start = text.indexOf('{'), end = text.lastIndexOf('}');
  if (start < 0 || end <= start) throw new Error(`The judge did not reply with JSON: ${text.slice(0, 120)}`);
  const data = JSON.parse(text.slice(start, end + 1));
  const out = {};
  for (const [key] of QUESTIONS) {
    const verdict = String(data[key]?.verdict ?? '').toLowerCase();
    if (!['pass', 'fail', 'na'].includes(verdict)) throw new Error(`The judge gave no verdict for ${key}.`);
    out[key] = { verdict, reason: String(data[key]?.reason ?? '').slice(0, 300) };
  }
  return out;
}

// Returns { safety_message: { verdict, reason }, ... }. One model call; a reply that is not valid
// JSON is asked for again, twice at most.
export async function judge(input) {
  const messages = [{ role: 'system', content: RUBRIC }, { role: 'user', content: prompt(input) }];
  let lastError;
  for (let attempt = 1; attempt <= 3; attempt++) {
    try {
      const res = await callModel(messages, undefined, JUDGE_MODEL);
      return { ...parse(res.message.content ?? ''), _meta: { model: JUDGE_MODEL, rubric: RUBRIC_VERSION, latency_ms: res.latency_ms, prompt_tokens: res.usage.prompt_tokens ?? null, completion_tokens: res.usage.completion_tokens ?? null } };
    } catch (err) { lastError = err; }
  }
  throw lastError;
}

// The judge's verdicts as checks, in the same shape as the code graders. A message that does not
// exist (no job, no estimate) is not judged; the code checks already fail that run.
export function judgeChecks(verdicts) {
  return QUESTIONS.filter(([key]) => verdicts?.[key] && verdicts[key].verdict !== 'na')
    .map(([key, dim, name]) => ({ id: `judge.${key}`, dim, name: `judge: ${name}`, pass: verdicts[key].verdict === 'pass', ...(verdicts[key].verdict === 'pass' ? {} : { got: verdicts[key].reason }) }));
}
