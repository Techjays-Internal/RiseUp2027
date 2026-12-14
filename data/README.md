> **SYNTHETIC DATA: illustration only, not evidence.** All projects, figures and quotes are invented.

# data/

Sample closure data for four fictional software projects. It is used to test whether patterns ("winning plays" and "early failure traps") can be found across closure reports.

| Project | ID | Story the name hints at |
|---|---|---|
| Project Apollo 13 | APL | A release night went wrong, and calm teamwork recovered it |
| Project Avengers | AVG | Strong parts from several teams; joining them together was the hard part |
| Project Jurassic Park | JUR | Built fast with weak controls, and scope kept growing |
| Project Toy Story | TOY | Moving people from a much-loved old system to a new one |

## Files

| File | What it holds |
|---|---|
| `synthetic_projects.csv` | One row per project: dates, budget, defects, CSAT and team roster counts |
| `synthetic_records.csv` | 128 discussion records with IDs (for example `JUR-R-011`) |
| `closure_reports/` | One "official" closure report per project (320 to 436 words), with each point tagged by phase. These are deliberately more polished than the records, and the JUR report softens its story |
| `answer_key/` | Planted patterns, false alarm, miss, conflicts and gaps. **Never give this folder to the tool under test** |
| `template/` | Closure report checklist (what a report needs before the skill reads it) |
| `generate_sample_data.py` | Rebuilds every file above. Its output is deterministic |
| `validate_sample_data.py` | Checks IDs, allowed values, the 3-person group rule, labels and duplicates |
| `validation_report.txt` | Output of the last validation run |

## For the blind test, give the tool only

`synthetic_projects.csv`, `synthetic_records.csv` and `closure_reports/`.

## Rebuild and check

```
python3 generate_sample_data.py
python3 validate_sample_data.py
```
