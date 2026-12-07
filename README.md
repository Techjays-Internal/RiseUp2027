# Team pulse: catching team strain before it shows in delivery

Rise Up 2027 · Project / Delivery Management · Week 2

An early risk radar for delivery teams. A 2-minute anonymous pulse, read together with a few sprint numbers, scores five warning signs per team (burnout, disengagement, role clarity, friction, focus) and suggests which conversation the project manager should have first. Team level only, never individuals. All data here is synthetic.

## What is in this folder

| Path | What it is |
| --- | --- |
| `docs/friday-write-up.md` (and `.docx`) | The Friday write-up, in the Rise Up template |
| `docs/pm-quick-guide.md` | One-page guide for another project manager to start next sprint |
| `skill/team-pulse-check/SKILL.md` | Claude skill that scores a team's sprint data and pulse results |
| `form/create_pulse_form.gs` | Google Apps Script: creates the anonymous form, sends it each sprint, reminds once, closes after 48 hours |
| `data/generate_team_pulse_data.py` | Generates the synthetic sample data (7 teams, 6 sprints) |
| `data/*.csv` | Sample data: sprints, risk scores per warning sign, anonymous comments, teams |

## Live links

- Friday write-up (Claude Doc): https://claude.ai/artifact/4YdToQMqvFB93VfrxbJQZn
- PM quick guide: https://claude.ai/artifact/8vdWDpb2Efx2Vk5iFrwirT
- Team pulse dashboard (sample data): https://claude.ai/artifact/LstuJbuLHNsQ95AoGanFmU
- Shared Drive folder: https://drive.google.com/drive/folders/16P0TWaEJDKYA4D03qOmBH9IBQqjzJBlM

## Reproduce the sample data

```bash
python3 data/generate_team_pulse_data.py data/
```
