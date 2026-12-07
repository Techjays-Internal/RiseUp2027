# Design: two ways to judge a promise

Status: draft for review. Nothing here is built yet.

## 1. The problem

Sales makes promises. Delivery has to honour them. The tool checks each promise before the SOW is signed.
The check needs a benchmark: something to measure the promise against. What the benchmark is depends on
the deal:

- **Mode A, existing product.** The customer wants something our platform already does, or nearly does.
  The benchmark is the platform's capability list and its standing limits.
- **Mode B, custom build.** The customer has a problem and we will build a solution. There is no
  capability list for it. The benchmark is what we have delivered before, how long and how much it took,
  and the architecture proposed for this deal.

Both modes produce the same report, so sales and delivery read one format. Only the benchmark and the
meaning of the statuses change.

## 2. Choosing the mode

The mode is chosen once per deal, when the deal is created. Sales or the pre-sales lead picks it, with a
default suggested from the documents: if the pitch names a product feature list, default to Mode A;
otherwise default to Mode B. The choice is shown on the report and can be changed before a run.

A deal can mix both: a platform for most of the scope, plus a custom piece. In that case each promise
is tagged with the mode that applies to it. This is a later step; version 1 uses one mode per deal.

## 3. Mode A: existing product (unchanged)

Benchmark: `config/reality_base.json` (capabilities, standing constraints, past issues).

| Status | Meaning |
|---|---|
| Covered | The platform does it as stated, and the wording is measurable. |
| Ambiguous | Partly supported, or vague. Needs a measure or a limit. |
| Not in reality base | Nothing on record covers it. Delivery confirms. |
| Not supported | The platform does not do it. |
| Conflicts with policy | Breaks a standing rule (SLA, unlimited tier, timeline). |

## 4. Mode B: custom build

Benchmarks, in order of weight:

1. **Past builds** (`config/past_builds.json`): comparable projects with scope, weeks, person-days, team size
   and lessons learned.
2. **Effort norms** (`config/effort_norms.json`): base effort per integration, uplifts for real-time,
   mobile, offline and SSO, contingency, vendor lead times.
3. **Standing policies**: minimum build time, SLA, data residency and similar rules. These apply to every
   build, so they reuse the same constraint list as Mode A.
4. **Proposed architecture**: the delivery side documents. A promise the architecture does not design for
   is flagged.

The five statuses keep their names, so the table and the variance ratio work unchanged. Their meaning
changes:

| Status | Mode B meaning |
|---|---|
| Covered | A comparable build exists, and the promise fits the effort norms. |
| Ambiguous | Feasible only once the scope is defined (a number, a limit, a definition of the word). |
| Not in reality base | No comparable build. A short spike is needed before it is promised. |
| Not supported | Beyond what we can deliver as stated, even with a spike (for example, a hosting limit). |
| Conflicts with policy | Breaks a timeline, SLA or data rule, whatever the effort. |

### Feasibility band (both modes)

Mode B adds one field to every promise: a feasibility band. It is the "good, ambitious, not possible"
judgement you described.

- **Achievable:** comparable build, within norms.
- **Ambitious:** possible, but it stretches the timeline or team, or depends on an unproven step.
- **Needs a spike:** no precedent. Time-box it before committing.
- **Not feasible as stated:** cannot be delivered as worded. Re-word it or remove it.

Mode A uses the same band, derived from the status: covered maps to achievable, ambiguous to ambitious,
unverified to needs a spike, unsupported and conflict to not feasible.

### Effort check

For each promise, the tool estimates effort using the norms, shows the range, and compares it with the
timeline the SOW states. The estimate is a rough guide for the pre-sales conversation, not a quote.

## 5. Inputs per mode

| Input | Mode A | Mode B |
|---|---|---|
| Sales side (pitch, RFP, SOW, call notes) | Yes | Yes |
| Delivery side (architecture, delivery notes) | Optional | Strongly recommended |
| Capability list | Required | Not used |
| Past builds | Not used | Required (simulated until real data is approved) |
| Effort norms | Not used | Required (placeholder until agreed) |

## 6. Testing without real data

When there are no past builds, or we are not allowed to use real ones, we test with simulated builds.

- **What is simulated:** `config/past_builds.json` and `config/effort_norms.json` are invented. They are
  labelled as such in the files, and the report says so whenever they are used.
- **What the simulation can show:** whether the tool reads the benchmark correctly, handles a missing
  match, and flags an unrealistic timeline. It cannot show whether our real estimates are accurate.
- **Realistic deals:** fictional customer briefs are written for each mode, with labels written before
  any run, in the same way as the three holdout deals.
- **Moving to real data:** anonymise the real builds (remove customer names, contacts and identifiers, keep
  scope, weeks and effort), review the result with the delivery lead, then replace the simulated file.

## 7. Where the learning is

Be clear about this with the team: **the AI does not learn from use.** Nothing in the tool retrains the
model. Each run starts from the same prompt and the same benchmark files. Learning happens in four places,
all of them under human control:

1. **The benchmark files.** When a delivery team finds a new limit or a lesson, a person adds it to the
   reality base or to the past builds. Every later deal is checked against it. This is the main learning
   loop, and it is manual on purpose.
2. **Human decisions.** Each promise can have a recorded decision and note in the review table. Today
   these are stored but not used. They can later show where the tool and people disagree most, which is
   the best source of new labels.
3. **Labels and tests.** The labelled deals show how accurate each version is. A change to the prompt or
   rules is kept only if the score improves on deals it was not tuned on.
4. **Prompt and rule changes.** Developers change the prompt or the rules after reading the test results.
   This is a deliberate release, not something the tool does on its own.

## 8. Same SOW, same result?

- **Rules engine:** deterministic. The same documents and the same benchmark always give the same output.
- **Claude engine:** not guaranteed. The model samples its answer, so the same documents can give slightly
  different wording, and occasionally a different status. We measured this: across five runs per deal,
  only about 33 of 54 labelled promises had the same status every time.
- **What we do about it:** report the run date and engine on every result; keep every run stored, so
  differences are visible; for important decisions, run twice and flag any promise whose status changes;
  test whether a fixed low randomness setting reduces the variation before we rely on it.

Consequence: a green or red result is a prompt for a conversation, not a verdict. The stored review
decision is what counts.

## 9. Build plan

1. **Mode selector and report label** (small): choose the mode per deal; show it on the report.
2. **Mode B prompt and benchmark loading** (medium): pass past builds and effort norms to the judgement
   step; add the feasibility band and the effort range.
3. **Simulated deals and labels** (small): three custom-build briefs with labels written before any run;
   check the tool against them.
4. **Real data, when approved** (depends on approval): anonymise past builds, replace the simulated file,
   repeat the check.
5. **Stability check** (small): measure run-to-run variation with and without a fixed low randomness
   setting.

## 10. Decisions (agreed)

1. **Custom builds are the common case.** Mode B is the main mode and gets built first. Mode A stays for
   deals that really are a product.
   - **Reusable framework.** Many customers share a framework but differ in use cases. The framework gets
     its own capability list (like Mode A), and Mode B checks the difference between the framework and
     the customer's use case. This is the third benchmark to add to Mode B.
2. **Past builds.** Real project data cannot be used. We will write reconstructed records from memory,
   with fictional names, and mark every field as "estimated, not actual". Whether anonymised totals
   (weeks, team size) may be used at all must be confirmed with whoever owns the data policy. Until then,
   the records stay simulated. Owner of the record: the delivery lead, to be named.
3. **Effort norms.** The Project Manager responsible for delivery owns each estimate, agreed with Product,
   Development and Account Management. The tool does not hold a fixed norm table. It proposes an effort
   range for the PM to confirm, and every figure shows who approved it.
4. **Reports are internal only.** Nothing from the tool goes to a customer. The suggested SOW wording is an
   internal draft for the sales and delivery team to use when they write the SOW themselves.

### What the decisions change

- Mode B is built first. Its benchmark is past builds, the framework capability list and the effort
  estimate that the PM confirms.
- Effort figures carry a status: proposed, confirmed by PM, or simulated. Only confirmed figures are used
  to plan a timeline.
- Access: every signed-in Techjays account can see every deal. This is agreed for the working model and
  is a known gap. Per-deal access (a list of people on each deal) is a later refinement.
