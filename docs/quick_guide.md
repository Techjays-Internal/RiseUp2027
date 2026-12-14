# Quick guide: plays-and-traps skill

Turns closure reports from past projects into a first-two-weeks plan for a new PM: winning plays to put in the plan and early failure traps to watch for, each with a check, an evidence label and a PM decision.

## 1. Set up and install (5 minutes)

1. In Claude, turn on code execution. Individual plans: **Settings > Capabilities > Code execution and file creation** (named **Create and edit files** in the newer layout). Team and Enterprise: an owner enables code execution and **Skills** under **Organization settings > Plugins & skills > Policy**.
2. Download `skill/plays-and-traps.zip`. Do not unzip it.
3. Upload it: click **Plugins** in the sidebar (or go to claude.ai/plugins), then **Add > Upload plugin**, and choose the zip. In the older layout: **Customize > Skills > + > Create skill > Upload a skill**.
4. Check that **plays-and-traps** is switched on in your skills list.

Source: [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude), Claude Help Center, checked 2026-12-18.

## 2. Inputs

**Required: closure reports**, at least 2, one Markdown, text or Google Doc export per project. Ask the previous PMs or check the project's shared Drive folder. Use `data/template/closure_report_checklist.md` to check each report has:

| Section | How to collect it |
|---|---|
| Project code | Three capital letters in the title, for example (APL). Assign one if missing |
| Summary | First paragraph of the closure report or closure email |
| Key figures | Planned and actual go-live and budget, change requests, UAT and production defects, client satisfaction: closure report, finance tracker, closure survey |
| What went well | Bullets from the closure report or final retrospective |
| What could be improved | Bullets from the closure report or final retrospective |


## 3. Run it

Attach the reports to the chat (**+ > Add files**). Do not point Claude at a folder on your computer, because that runs the checks on your PC, where Python may not be installed. Then ask: *"Use plays-and-traps on these closure reports and give me lessons for a new PM."* Claude replies in 3 lines, shows the dashboard and attaches two checklists as Word files that open in Google Docs: your first two weeks, and all lessons by phase. On a shared dashboard, the **Download** buttons save the same checklists. The full report, with sources, is saved as a file.

## 4. Ground rules

- **The PM decides.** You decide which checklist items to act on, and how.
- **Group level only.** Remove people's names. Groups of fewer than 3 people are never named.
- **No guessing.** Blank or unclear figures are flagged, not filled.
- **Evidence labels.** Strong = seen in 3 or more projects, Emerging = 2, Single-project = 1. Lessons are starting points to test on your project, not rules.
