# Output template

Copy this structure. Replace everything in angle brackets.

```
# Plays and traps: draft for PM review

Data used: <file names>. Run date: <YYYY-MM-DD>. Projects: <N>. Records: <N>.
Status: DRAFT. Nothing here goes into the library until a PM confirms it in the review section.

- **Winning play:** a habit that helped a past project and is worth repeating.
- **Early failure trap:** a warning sign that showed up before the damage. Spot it early and act.

## 1. Project baselines
| Project | Go-live slip (days) | Budget variance (k, %) | Change requests | UAT defects | Escaped defects | CSAT | Source |
|---|---|---|---|---|---|---|---|
| <ID> | <n> | <+n, +n.n%> | <n> | <n> | <n or unknown> | <n or unknown> | projects.csv row <ID> |

Largest go-live slip: <ID>. Largest budget variance: <ID>.

## 2. Evidence matrix
Symbols: ✓ seen, – not seen.
| Pattern | Type | <P1> | <P2> | <P3> | <P4> | Label |
|---|---|---|---|---|---|---|
| <name> | Winning play | ✓ Seen: <IDs> | – Not seen | ... | ... | Strong: seen in 3 of 4 projects |

Text alternative: <one sentence per pattern, e.g. "Walk through real cases first: winning play, seen in APL, AVG and TOY.">

## 3. Pattern cards

### <Pattern name> (<Winning play / Early failure trap / Winning play and early failure trap>)
- **What it is:** <one line, plain words>
- **Label:** <Strong / Emerging / Single-project lesson>, seen in <N> of <M> projects. Speaker groups: <n> (<pooled group names>). <Tags, if any>
- **Evidence:** <record IDs per project>
- **In their words:** "<exact quote>" (<ID>); "<exact quote>" (<ID>)
- **Early signal (early failure traps only):** first hint <ID> (<phase>), damage showed <ID> (<phase>). <Early / Not early>
- **Differentiator check (winning plays, any label):** <passes / common practice, not a differentiator, because also seen in <ID> / provisional / not possible: too few projects>
- **Counter-evidence:** <IDs and one line, or "none found">
- **What a new PM can check in weeks 1 to 4:** <one or two concrete checks>

## 4. Single-project lessons
<Same card format and the same field names as above, including What it is and What a new PM can check in weeks 1 to 4. Keep each field short.>

## 5. Conflicts between closure reports and records
| Closure report says | Records show | IDs |
|---|---|---|

## 6. Review section (PM to complete)
**Inputs used:** <files, record count per project>
**Inputs missing or flawed:** <each finding from check_inputs.py with its ID>
**Quotes relied on:** <every quoted record ID>
**Context or unknown:** <anything not backed by the data>

| Pattern | Claude's label | PM decision (Confirm / Override / Remove) | PM note |
|---|---|---|---|
| <name> | <label> | | |

Reviewed by: <role, not name> Date: <YYYY-MM-DD>
```
