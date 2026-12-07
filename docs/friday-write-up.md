# Team pulse: catching team strain before it shows in delivery

Dec 10, 2026 · @Vidhya Ramamoorthy

**Name:** Vidhya Ramamoorthy · **Team:** Project Management · **Track:** Project / Delivery Management · **Week:** 2 · **Topic:** Team pulse: catching team strain before it shows in delivery

## What I tried

Teams rarely lose steam out of the blue. The signs show up early: risks raised and ignored, strong performers who now do only what is assigned, and "it wasn't in my queue" in every delay review. Velocity shows what a team delivered, not whether it will still be intact next quarter.

The goal: spot burnout, disengagement, role confusion, handoff friction and shifting focus early, before they affect delivery or retention. Starting from a list of red flags from real projects, Claude helped turn this into a 5-question anonymous pulse, a simple score, sample data for 7 teams, a self-running Google Form and a live dashboard.

**Key point: the team that looks fine on the velocity chart may be the one at risk.**

&#91;embedded content: five warning signs · one squad score\]

### The pulse questions

Anonymous, rated 1 (strongly disagree) to 5 (strongly agree), sent on the last day of the sprint. About 2 minutes.

1. **Burnout:** I can manage my workload without giving up my personal time.
2. **Disengagement:** When I raise a risk or an idea, it is heard and acted on.
3. **Role clarity:** I'm clear on what's expected of me in my current role, and it matches what I was told when I joined or when my role last changed.
4. **Friction:** I'm brought in early enough to do my part well.
5. **Focus:** I know what our sprint is meant to achieve, and it doesn't keep changing midway.

Plus one rotating question (Recognition, Support, or Say in how we work) and an optional comment: *What's one thing that would make next sprint better?* Career growth is left to the line manager's 1:1. The questions draw on [Maslach and Leiter](https://www.weforum.org/stories/2022/12/burning-out-work-fix-problem-relationship-mental-health/), [Edmondson](https://amycedmondson.com/psychological-safety/), [Gallup Q12](https://www.gallup.com/q12-employee-engagement-survey) and Spotify's Squad Health Check.

### What is measured

Everything is read per team, never per person. Each signal is Healthy (0), Watch (50) or At risk (100). A warning sign is the average of its signals, and the team score is the average of the five: under 30 is Healthy, 30 to 54 is Watch, 55 or more is At risk. The highest warning sign shows which conversation to have first.

| Warning sign | Signal | Healthy | Watch | At risk |
| --- | --- | --- | --- | --- |
| Burnout | Messages after 9 PM or on weekends, vs the team's own normal | up to +5 points | +6 to +15 points | over +15 points |
| Burnout | Leave cancelled for delivery | 0 | 1 | 2 or more |
| Disengagement | Pulse response rate | 85% or more | 60 to 84% | below 60% |
| Disengagement | Risks and ideas raised, vs the team's own normal | 80% or more | 50 to 79% | below 50% |
| Role clarity | Tickets reassigned 2 or more times | up to 5% | 6 to 15% | over 15% |
| Friction | Stories where QA or another team was looped in after sprint start | up to 10% | 11 to 25% | over 25% |
| Friction | "Not my fault", "not in my queue" or "looped in late" in delay reviews | 0 | 1 to 2 | 3 or more |
| Friction | Testing window left once the build reached the QA environment, vs plan | 80% or more | 50 to 79% | below 50% |
| Friction | Environment ready on the agreed date (Infra handoff) | on time | 1 to 2 days late | 3 or more days late |
| Focus | Work added or changed after sprint start | up to 10% | 11 to 25% | over 25% |

Each pulse question adds one signal to its warning sign: 3.8 or more is Healthy, 3.0 to 3.7 is Watch, below 3.0 is At risk. The testing-window and environment signals start with the pilot.

### Numbers show where, words show why

Numbers show which team to look at; anonymous comments show why. Neither is enough alone, and when the comments go quiet, that is a signal too.

| Warning sign | Numbers (where) | Words (why) |
| --- | --- | --- |
| Burnout | After-hours messages, leave cancelled, workload score | Open pulse comment, 1:1 |
| Disengagement | Response rate, risks raised, risk-heard score | Neutral or one-word comments |
| Role clarity | Ticket reassignments, role score | "Where is my role heading?" |
| Friction | Late involvement, testing window, environment readiness | "Not in my queue", "environment wasn't ready", "build came in late" |
| Focus | Scope changes, goal-clarity score | "Priorities changed again" |

**Friction is often a handoff chain, not a clash.** Dev pushes to the QA environment late, so QA has too little time to test. Dev points out that Infra provided the environment late. Each team is right about its own queue, and no one owns the whole chain.

**Read between the lines.** People rarely state concerns directly. Instead of "people are interviewing", they ask "Is the hike cycle on time this year?". A polite question is often the strongest signal.

### Seven sample teams

Synthetic but deliberately messy: 7 teams (55 people), 6 sprints, 298 anonymous comments tagged only by role, with noise, skipped answers, one false alarm and one missed exit.

| Team | Situation | Score, Sprint 1 → 6 | Biggest warning sign |
| --- | --- | --- | --- |
| Avengers | The healthy benchmark, yet one person leaves in Sprint 5 with no warning. | 0 → 0 | None. This is the miss. |
| Batman | Raised risks, received a bigger target anyway. Late nights, Diwali leave cancelled, then velocity fell from 38 to 22. One exit in Sprint 6. | 0 → 55 (peak 72) | Burnout from Sprint 3, three sprints before the exit |
| Hulk | New PO in Sprint 2. "Would like to understand where my role is heading." | 0 → 32 (peak 55) | Role clarity |
| Tom & Jerry | Sale deadlines, a late test environment, builds reaching QA at 9 PM and "it wasn't in my queue". | 5 → 22 (peak 57) | Friction |
| Ant-Man | Velocity flat at 28. Pulse responses fall from 100% to 38%, risks raised from 4 to 0, and mid-sprint scope changes rise to 31%. | 10 → 50 | Disengagement and focus |
| Simba | Started At risk. A retro reset in Sprint 4 turned it around. | 50 → 0 (peak 63) | None now |
| Flash | Works US hours by choice: 31% of messages after 9 PM, every other signal healthy. | 0 → 0 | None. A fixed rule would flag it. This is the false alarm. |

## What worked

- **Starting from field experience.** A handwritten list of red flags became the backbone. Claude helped group it into five warning signs and challenged the weak ones.
- **A simple score.** Healthy, Watch or At risk, using plain averages that anyone can check by hand.
- **Reading friction as a handoff chain.** Tracking the testing window and environment readiness makes "not in my queue" visible, so the fix is a shared ready-by date, not blame.
- **Numbers plus words.** The numbers point to the team; the comments explain why.
- **One click per sprint.** One Google Apps Script per team sends the form, reminds once after 24 hours, closes after 48, and saves each sprint in its own tab.
- **One screen for the story.** A colour grid of every team's risk by sprint, and velocity against risk on one chart. Ant-Man's flat velocity under a rising risk line makes the point on its own.
- **How it was checked:** on messy sample data, it flagged Batman three sprints before an exit and caught Ant-Man while velocity looked perfect. This is a demo, not a validation.
- **Claude as a working partner across tools.** It drafted the doc, built the dashboard and the form script, and kept the Drive folder up to date.
- **Claude features used:** Claude Docs (this doc and its diagram), project threads, project files, the Google Docs and Google Drive connectors, Claude skills for the scoring, and a live dashboard.

## What I would reuse

- The 5 pulse questions: any project manager can send them next sprint.
- The team-pulse-check skill, which scores a team's sprint numbers and pulse results and suggests which conversation to have first.
- The Google Form script: copy it into script.google.com, fill in the team, run `setup` once and `startPulse` each sprint. About 10 minutes to set up and 15 minutes a sprint; the steps are in the [PM quick guide](https://claude.ai/artifact/8vdWDpb2Efx2Vk5iFrwirT).
- The signal table, including the testing-window and environment-readiness signals.
- The 1:1 checklist, for signs that belong to one person and not on a dashboard: always-neutral feedback, someone who stopped raising risks, needing to be chased for feedback, answering only urgent messages. Compare each person with their own normal.
- The friction fix: agree ready-by dates for the environment, the build and the testing window at sprint planning, and review missed handoffs with all the teams in the chain together.
- The sample-data approach: write each team's story first, generate the data, then check that the data tells the story.

## What I would warn others about

- **Ask for options before a build.** Team names took four rounds. Asking for suggestions first avoided three rebuilds.
- **Ask for suggestions before a rewrite, and review changes before they go in.** Asking Claude to propose wording first, and to apply it only after a go-ahead, saved rework and tokens. This is now saved as a Claude skill.
- **Check Claude for bias from your own framing.** The first list followed the five categories given at the start. Asking for an unbiased view from a project manager's standpoint changed what is tracked.
- **Match the organization's tools.** Early drafts assumed Jira, Slack and Teams. State up front that the organization uses Google Workspace.
- **Validate before you share.** A skill file failed to upload because of how it was packaged. Ask Claude to validate files before they are uploaded.
- **Keep it at team level.** As soon as it looks like tracking individuals, people stop answering honestly. Hide role tags when a role has fewer than 3 people.
- **People hint rather than state.** Treat polite questions as signals, and make sample comments sound like real people, not one repeated line.
- **Define each warning sign in the team's own terms.** The textbook meaning of friction is conflict. In delivery teams it is usually "not in my queue", so separate retros per team end in "not my fault".
- **Synthetic data shows the idea; it cannot prove it.** The team stories were written first, so the model was always going to find them. Fixed thresholds raise false alarms (Flash), and some exits (Avengers) no pulse will catch. Pilot with 2 or 3 teams for 3 to 6 sprints, compare exits flagged ahead with flags that led nowhere, and only then set thresholds. Give each team 3 sprints to set a baseline.
- **Ask Claude to challenge the work, and its own output.** Its review dropped two red flags that could not be measured, swapped growth for focus on the sprint goal, and cut three dashboard charts to two.
- **A score starts the conversation; it does not replace it.**

## Where is the documentation

- This doc
- [Team pulse: PM quick guide](https://claude.ai/artifact/8vdWDpb2Efx2Vk5iFrwirT), a one-page handout for project managers
- [Team pulse dashboard](https://claude.ai/artifact/LstuJbuLHNsQ95AoGanFmU) (sample data)
- [Shared Drive folder](https://drive.google.com/drive/folders/16P0TWaEJDKYA4D03qOmBH9IBQqjzJBlM): form script, team-pulse-check skill, data generator and sample data

## What I will demo

The [Team pulse dashboard](https://claude.ai/artifact/LstuJbuLHNsQ95AoGanFmU), in 5 minutes:

1. **Velocity first.** Ant-Man looks like the strongest team: a steady 28 points every sprint.
2. **Then the pulse.** Ant-Man is at Watch and rising: responses dropped from 8 people to 3, risks raised from 4 to none, and a Sprint 6 comment asks *"Just checking, is the hike cycle on time this year?"*
3. **Batman.** Burnout reached At risk in Sprint 3, two sprints before velocity fell.
4. **Simba.** One honest retro took the score from 63 to 0.
5. **Close** with the limits (Flash and Avengers) and the Google Form a project manager sends with one click.
