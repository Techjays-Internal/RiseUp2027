# Team pulse: PM quick guide

Dec 11, 2026 · @Vidhya Ramamoorthy

## What it is

A 2-minute anonymous pulse your team answers on the last day of each sprint, read together with a few sprint numbers. It tells you which warning sign is rising in your team, and which conversation to have first, before it shows up in delivery. Ten minutes to set up, about 15 minutes a sprint. Everything runs in Google Workspace and Claude.

## The questions

Rated 1 (strongly disagree) to 5 (strongly agree).

| Warning sign | Question |
| --- | --- |
| Burnout | I can manage my workload without giving up my personal time. |
| Disengagement | When I raise a risk or an idea, it is heard and acted on. |
| Role clarity | I'm clear on what's expected of me in my current role, and it matches what I was told when I joined or when my role last changed. |
| Friction | I'm brought in early enough to do my part well. |
| Focus | I know what our sprint is meant to achieve, and it doesn't keep changing midway. |
| Rotating | Recognition, Support or Say in how we work, one per sprint. |

Optional: *What's one thing that would make next sprint better?*

**About friction.** It rarely looks like open conflict. It looks like "not in my queue": the build reaches the QA environment late, so QA has too little time to test, and Dev points out that Infra provided the environment late. Track the testing window and whether the environment was ready on the agreed date, and review missed handoffs with all the teams in the chain together.

## Four steps

**1. Set up once (10 minutes)**

1. Copy the form script (`create_pulse_form.gs`) into a new project at script.google.com.
2. Fill in your team name, team emails and team size at the top.
3. Run `setup`. It creates your own anonymous form and responses sheet. Only you see your team's answers.
4. Tell the team what it is for, that it is anonymous, and what you will do with it.

**2. Every sprint (one click)**

1. On the last day of the sprint, run `startPulse`. The team gets the form by email.
2. It reminds once after 24 hours and closes after 48 hours, or when everyone has answered. Each sprint gets its own tab, with averages on the Summary tab.
3. Note a few sprint numbers: points committed and done, work added after sprint start, tickets bounced between people, stories where QA came in late, testing days left once the build reached QA, days the environment was late, leave cancelled.

**3. Read the results (5 minutes)**

1. Open Claude, upload the Summary tab and your sprint numbers, and ask: "Run team-pulse-check on my team for this sprint."
2. You get the team's score (Healthy, Watch or At risk), the warning sign that moved, the comments behind it, and the conversation to have first.
3. Read the comments between the lines. "Will the next release also be on a weekend?" is a signal, and so is "it wasn't in my queue".

**4. Act on it**

- Have the suggested conversation within the next sprint.
- Tell the team one thing you changed because of the pulse. That is what keeps people answering.
- Career growth and pay go to the line manager, not the dashboard.

## Ground rules

- **Team level only.** Never try to work out who said what. Hide role tags when a role has fewer than 3 people.
- **Compare a team with its own normal,** not with other teams.
- **Give it 3 sprints** to set a baseline. Do not act on one bad week.
- **A score starts the conversation; it does not replace it.**

Everything you need, including the form script, the Claude skill and this guide, is in the [shared Drive folder](https://drive.google.com/drive/folders/16P0TWaEJDKYA4D03qOmBH9IBQqjzJBlM). Questions? Ask @Vidhya Ramamoorthy.
