"""Generate the SYNTHETIC sample data for the Cross-Project Pattern & Anti-Pattern Library.

ALL DATA PRODUCED BY THIS SCRIPT IS SYNTHETIC. It is an illustration, not evidence.
Projects, figures and quotes are invented. No real project, client or person is described.

Output (written next to this script):
  synthetic_projects.csv           one row per project (headline figures, team roster counts)
  synthetic_records.csv            discussion records from retros, triage, reviews, client meetings and emails
  closure_reports/<ID>_*.md        one closure report per project (the "official" summary)
  answer_key/planted_patterns.md   what was planted (for the blind test; never give it to the tool)
  answer_key/record_labels.csv     record_id -> planted pattern codes

The output is deterministic: running the script again gives identical files.
Standard library only. Run:  python3 generate_sample_data.py
"""

import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LABEL = "SYNTHETIC DATA: illustration only, not evidence."

GROUPS = ["Product & BA", "Dev", "QA", "Delivery Manager/Architect", "Client"]
DMA = "Delivery Manager/Architect"
PBA = "Product & BA"

# ---------------------------------------------------------------------------
# Projects. Blank string = deliberate gap.
# ---------------------------------------------------------------------------
PROJECT_FIELDS = [
    "project_id", "project_name", "domain",
    "team_size", "product_ba_count", "dev_count", "qa_count", "dm_arch_count", "client_participants",
    "planned_start", "planned_golive", "actual_golive", "closure_date",
    "planned_budget_k", "actual_budget_k", "change_requests_logged",
    "uat_defects", "prod_defects_escaped", "client_csat_5pt",
]

PROJECTS = [
    dict(project_id="APL", project_name="Project Apollo 13",
         story_hint="Release night went wrong; calm teamwork recovered it",
         domain="Refunds and payments platform",
         team_size=8, product_ba_count=2, dev_count=3, qa_count=2, dm_arch_count=1, client_participants=4,
         planned_start="2025-02-03", planned_golive="2025-07-25", actual_golive="2025-07-28",
         closure_date="2025-09-01", planned_budget_k=420, actual_budget_k=446, change_requests_logged=6,
         uat_defects=41, prod_defects_escaped=3, client_csat_5pt=4.4),
    dict(project_id="AVG", project_name="Project Avengers",
         story_hint="Strong parts from several teams; joining them together was the hard part",
         domain="Customer self-service portal (billing and identity integrations)",
         team_size=10, product_ba_count=2, dev_count=4, qa_count=2, dm_arch_count=2, client_participants=3,
         planned_start="2025-04-07", planned_golive="2025-10-31", actual_golive="2025-11-28",
         closure_date="2025-12-15", planned_budget_k=610, actual_budget_k=668, change_requests_logged=9,
         uat_defects=63, prod_defects_escaped=7, client_csat_5pt=3.9),
    dict(project_id="JUR", project_name="Project Jurassic Park",
         story_hint="Built fast with weak controls; scope kept growing",
         domain="Retail sales and supplier analytics dashboard",
         team_size=9, product_ba_count=2, dev_count=4, qa_count=2, dm_arch_count=1, client_participants=5,
         planned_start="2025-01-13", planned_golive="2025-06-30", actual_golive="2025-10-17",
         closure_date="2025-11-07", planned_budget_k=380, actual_budget_k=512, change_requests_logged=3,
         uat_defects=118, prod_defects_escaped="", client_csat_5pt=2.8),
    dict(project_id="TOY", project_name="Project Toy Story",
         story_hint="Moving people from a much-loved old system to a new one",
         domain="Legacy customer records system migration",
         team_size=7, product_ba_count=2, dev_count=2, qa_count=2, dm_arch_count=1, client_participants=6,
         planned_start="2025-06-02", planned_golive="2025-12-19", actual_golive="2026-01-30",
         closure_date="2026-02-27", planned_budget_k=350, actual_budget_k=371, change_requests_logged=4,
         uat_defects=37, prod_defects_escaped=4, client_csat_5pt=""),
]

# ---------------------------------------------------------------------------
# Records: (date, phase, forum, speaker_group, record_type, text, planted_codes)
# Dates are mostly ISO; a few use other formats on purpose (noise).
# record_type "" = deliberately left blank (gap). Some types are mis-labelled on purpose.
# planted_codes are written ONLY to the answer key, never to synthetic_records.csv.
# ---------------------------------------------------------------------------
RECORDS = {
"APL": [
 ("2025-02-06", "Discovery", "Client steering", "Client", "Decision",
  "Honestly we'd rather see something we can click on by end of month than get another 40 page spec. Happy to lose the fancy document if it means that.", "W1"),
 ("2025-02-11", "Discovery", "Backlog refinement", PBA, "Best practice",
  "Sat with the ops lead and went through 3 real refund cases start to finish before writing any stories. Two of our assumptions were wrong within about 10 mins, glad we did this first", "W1"),
 ("2025-02-24", "Design", "Architecture review", DMA, "Decision",
  "Agreed a 2-day spike on the ledger service before committing. If we can't prove retries are safe, we go with the queue approach instead.", "W2"),
 ("2025-03-03", "Design", "Architecture review", "Dev", "Lesson learnt",
  "spike was worth it. retry handling is way messier than we thought, rather find that out now than in sprint 6", "W2"),
 ("2025-03-14", "Build", "Sprint retro", "QA", "Best practice",
  "being in refinement from the start = we write test cases with the story instead of after it gets thrown over to us. pls keep this", "W4"),
 ("2025-03-21", "Build", "Sprint retro", "Dev", "Risk/issue",
  "PRs sitting 2-3 days waiting for review. everyone's queued behind the same reviewer. can we spread this out?", ""),
 ("2025-03-28", "Build", "Client steering", "Client", "Appreciation",
  "Today's walkthrough was the first time I could actually picture my team using this. Please keep these coming.", "W1"),
 ("2025-04-04", "Build", "Sprint retro", DMA, "Decision",
  "Review rota from next sprint: any two devs can approve, no single bottleneck. Check in 2 sprints whether it's helping.", ""),
 ("2025-04-11", "Build", "Weekly status report", DMA, "Risk/issue",
  "Amber. Card network sandbox access still pending with client IT. Raised at steering, client-side owner agreed, target 18 Apr. Mocked responses in the meantime.", "W5"),
 ("2025-04-17", "Build", "Client email", "Client", "Risk/issue",
  "Hi all, quick update on the sandbox creds. Our security team need a form signed off before they can issue them, so realistically end of next week. Sorry about this.", ""),
 ("2025-04-25", "Build", "Sprint retro", "Dev", "Lesson learnt",
  "the mocks were way too nice to us lol. real sandbox throws error codes we never handled", "T3"),
 ("2025-05-09", "Build", "Client steering", "Client", "Decision",
  "OK, partial refunds go to phase 2 so we keep the date. Not thrilled, but it's the right call.", "W6"),
 ("2025-05-16", "Build", "Backlog refinement", PBA, "Best practice",
  "From now on every CR gets a short impact note (effort / date risk / what drops out) and the sponsor signs before it goes anywhere near the backlog.", "W6"),
 ("2025-06-02", "Test", "QA defect triage", "QA", "Risk/issue",
  "regression ~70% automated. manual bit still takes 2 full days, tight vs the release window", ""),
 ("2025-06-09", "Test", "QA defect triage", "QA", "Risk/issue",
  "DEF-212 logged High, got downgraded to Low as an 'edge case'. it's the default refund path for one whole currency?? need a call on this", ""),
 ("13/06/2025", "Test", "QA defect triage", "Dev", "",
  "rounding bug on multi currency refunds fixed. root cause = a library default nobody had read the docs for", ""),
 ("2025-06-16", "Test", "QA defect triage", "Dev", "Decision",
  "Agreed a severity guide with QA: if it touches money it's High, no debate. Should save us 20 mins every triage.", "W4"),
 ("2025-06-20", "UAT", "Client email", "Client", "Risk/issue",
  "Hi team, heads up that two of our UAT testers have been pulled onto month-end close next week. We'll do what we can but progress may be slower than planned.", "T11"),
 ("2025-06-24", "UAT", "Weekly status report", DMA, "Decision",
  "UAT window extended by 3 days to cover reduced client tester capacity over month-end. Go-live date unchanged.", "T11;W5"),
 ("2025-06-27", "UAT", "Client steering", "Client", "Appreciation",
  "UAT's been miles smoother than our last vendor project. The daily defect summary in the shared sheet really helps.", ""),
 ("2025-07-04", "UAT", "Client email", "Client", "Decision",
  "Hi, just checking we're still on track for go-live on 11 July? That's the date in our board pack so want to make sure we're aligned.", "C2"),
 ("2025-07-07", "UAT", "Weekly status report", DMA, "Decision",
  "Go-live remains 25 July (agreed at steering 9 May). Replied to sponsor so the board pack can be corrected.", "C2;W5"),
 ("2025-07-25", "Release", "Incident review", DMA, "Risk/issue",
  "01:40 release paused, data migration step failed on the prod ledger table. Rollback started 02:05.", "W3"),
 ("2025-07-26", "Release", "Incident review", "Dev", "Lesson learnt",
  "prod had a column staging didn't. all our dry runs were on a snapshot thats 3 months old. that one's on us", "T3"),
 ("2025-07-27", "Release", "Incident review", "QA", "Best practice",
  "having one person running the bridge call and everyone else heads down made such a difference. nobody talking over each other", "W3"),
 ("2025-07-28", "Release", "Incident review", DMA, "Best practice",
  "Blameless write-up out within 48 hrs. Focus on what the process let through, not who ran the script.", "W3"),
 ("2025-08-08", "Post Go-Live", "Client steering", "Client", "Appreciation",
  "To be honest the rollback night is the reason we'd work with this team again. We knew what was going on before we had to chase anyone.", "W3;W5"),
 ("2025-08-15", "Post Go-Live", "Sprint retro", "Dev", "Lesson learnt",
  "refresh staging from masked prod before ANY release that touches data. should've been on the checklist from day 1", "T3"),
 ("2025-08-20", "Post Go-Live", "QA defect triage", "QA", "Risk/issue",
  "3 got through to prod, all in the report exports. nothing in payments thankfully, but exports are the first thing finance opens", ""),
 ("2025-08-22", "Post Go-Live", "Sprint retro", PBA, "Lesson learnt",
  "we never wrote ACs for the exports bc they were 'just a download'... users didn't see it that way", "T9"),
 ("2025-08-29", "Post Go-Live", "Sprint retro", "Dev", "Appreciation",
  "massive thanks to QA for staying on the bridge till 5am and somehow still being the calmest people on the call", ""),
 ("2025-09-01", "Post Go-Live", "Weekly status report", DMA, "Decision",
  "Hypercare closed. Handover pack signed by client ops. 4 low items moved to support backlog.", ""),
],
"AVG": [
 ("2025-04-10", "Discovery", "Backlog refinement", PBA, "Best practice",
  "Put every system the portal touches on one page: owner, contact, who to call when it breaks. 3 owners still TBC which is... not great", "T4"),
 ("2025-04-16", "Discovery", "Client email", "Client", "Decision",
  "Hi team, just so you're aware, billing and identity sit under a different business unit. Happy to do intros but they do set their own priorities.", "T4"),
 ("2025-04-29", "Design", "Architecture review", DMA, "Decision",
  "Contract-first for all integrations: agreed API spec before build. Any change means a new spec version, not a chat message.", "W2"),
 ("2025-05-06", "Design", "Architecture review", "Dev", "Risk/issue",
  "identity spec still says DRAFT at the top. we're building against it anyway. feels like borrowing trouble", "T4"),
 ("2025-05-16", "Build", "Sprint retro", "Dev", "Risk/issue",
  "story said 'user can update profile'. we built name + email. turns out they meant address, phone, marketing prefs, the lot", "T9"),
 ("2025-05-19", "Build", "Backlog refinement", PBA, "Lesson learnt",
  "fair point from dev on the profile story. I knew what I meant, just didn't write it down. adding worked examples to every AC from now on", "T9"),
 ("2025-05-23", "Build", "Sprint retro", "Dev", "Appreciation",
  "pairing FE + BE this sprint roughly halved the rework. nobody sat around waiting on anyone", ""),
 ("2025-06-06", "Build", "Sprint retro", "QA", "Best practice",
  "agreed DoD with dev: it's not done until it passes against the real stub, not a local mock", "W4"),
 ("2025-06-13", "Build", "QA defect triage", "QA", "Risk/issue",
  "DEF-88 won't repro on dev's laptop, fails every single time in the QA env. different runtime version between the two. again.", "T3"),
 ("2025-06-20", "Build", "Weekly status report", DMA, "Risk/issue",
  "Billing API delivery slipped 2 sprints (their side). Our stories are complete but can't be tested end to end.", "T4"),
 ("2025-06-27", "Build", "Sprint retro", "Dev", "Decision",
  "pinning all versions in the environment config so local = QA = staging. no more 'works on mine'", ""),
 ("2025-07-04", "Build", "Sprint retro", PBA, "Lesson learnt",
  "every team says their bit is finished. it's nobody's actual job to check the bits fit together", "T4"),
 ("2025-07-11", "Build", "Backlog refinement", PBA, "Risk/issue",
  "just found out 2 'small changes' went in because client folks messaged devs directly. not in the backlog, not estimated, not tested", "T1"),
 ("2025-07-18", "Build", "Client email", "Client", "Risk/issue",
  "Hi, our leadership had a look at the test portal this morning and pages were taking 15+ secs to load. This really isn't acceptable at this stage, can you treat it as urgent pls.", "FA1"),
 ("2025-07-19", "Build", "Weekly status report", DMA, "Risk/issue",
  "Performance escalation raised to Red pending investigation. Load test booked for Mon.", "FA1"),
 ("2025-07-22", "Build", "Architecture review", "Dev", "Lesson learnt",
  "slowness was the env not the app. debug logging left on + a tiny DB. same build on the perf env loads in under 2s", "FA1"),
 ("2025-07-24", "Build", "Client email", "Client", "Appreciation",
  "Thanks for explaining so quickly, the side-by-side numbers helped a lot. Panic over on our side!", "FA1"),
 ("2025-07-30", "Build", "Sprint retro", DMA, "Lesson learnt",
  "Label environments clearly and tell the client which one they're looking at. Lost 3 days to a scare we didn't need.", "FA1"),
 ("2025-08-15", "Test", "QA defect triage", "QA", "Risk/issue",
  "half this week's defects are ping-ponging between us and billing, 'works on our side'. someone has to own the joins", "T4"),
 ("2025-08-22", "Test", "QA defect triage", "Dev", "Decision",
  "Joint triage w/ billing + identity Tue & Thu. Every defect leaves the call with one owner.", "W7"),
 ("2025-09-05", "Test", "Sprint retro", "QA", "Appreciation",
  "joint triage is actually working, ping-pong defects down from 14 to 3 in 2 wks", "W7"),
 ("2025-09-12", "Test", "Backlog refinement", PBA, "Risk/issue",
  "client keeps adding 'just one more field' to the profile page. each one's tiny. together they're a sprint", "T1"),
 ("2025-09-19", "Test", "Weekly status report", DMA, "Decision",
  "CR form introduced. Anything new after 1 Sep goes through impact assessment first.", "W6"),
 ("2025-10-03", "UAT", "QA defect triage", "QA", "Risk/issue",
  "UAT data for billing still not loaded. testing with 3 accounts, covers maybe a third of the cases", "T3"),
 ("2025-10-17", "UAT", "Client email", "Client", "Risk/issue",
  "Hi, a few of our UAT testers can't log in with their normal accounts. Is that expected or something on our side?", "T4"),
 ("2025-10-20", "UAT", "Architecture review", DMA, "Lesson learnt",
  "Identity changed token expiry without telling anyone downstream. Contract-first only works if everyone sticks to the contract.", "T4;W2"),
 ("2025-10-31", "UAT", "Weekly status report", DMA, "Decision",
  "Go-live moved to 28 Nov. Billing integration defects still open (5 high).", ""),
 ("2025-11-28", "Release", "Sprint retro", "Dev", "Appreciation",
  "clean go-live after all that drama. the cutover checklist we borrowed from another team = gold", ""),
 ("2025-12-05", "Post Go-Live", "QA defect triage", "QA", "Risk/issue",
  "7 in prod, 5 of them at the billing join. pattern's pretty obvious at this point", "T4"),
 ("2025-12-12", "Post Go-Live", "Sprint retro", PBA, "Lesson learnt",
  "next time name an integration lead in week 1, even part time. we only created that role in month 5", "T4;W7"),
 ("2025-12-15", "Post Go-Live", "Sprint retro", "Dev", "",
  "stub server finally has docs. would've saved the new joiners a week back in june", ""),
],
"JUR": [
 ("2025-01-15", "Discovery", "Client steering", "Client", "Decision",
  "We have to be in market before spring. Whatever it takes, the date is the date.", "T1"),
 ("2025-01-20", "Discovery", "Backlog refinement", PBA, "Risk/issue",
  "reqs workshop got cut to half a day. we've got headlines, not details", "T1"),
 ("2025-01-29", "Design", "Architecture review", DMA, "Risk/issue",
  "Proposed a proper data layer before screens. Group agreed to 'revisit after MVP'.", "T5"),
 ("2025-02-03", "Design", "Architecture review", "Dev", "Decision",
  "going straight to screens, queries wired from the UI for now. will refactor later", "T5"),
 ("2025-02-14", "Build", "Sprint retro", "Dev", "Appreciation",
  "crazy velocity this sprint and the client loved the demo 🚀", ""),
 ("2025-02-21", "Build", "Client steering", "Client", "Decision",
  "Love it. Could we get the supplier view in as well? Should be pretty similar I'd think.", "T1"),
 ("2025-02-28", "Build", "Backlog refinement", PBA, "Risk/issue",
  "supplier view is 'similar' the way a cat is similar to a tiger. 3 new data sources for starters", "T1"),
 ("2025-03-07", "Build", "Weekly status report", DMA, "Decision",
  "Status: Green. Supplier view absorbed within existing plan.", "T2"),
 ("2025-03-14", "Build", "Sprint retro", "Dev", "Lesson learnt",
  "we said yes to supplier view in the room. nobody estimated it. like, at all", "T1"),
 ("2025-03-21", "Build", "Sprint retro", "QA", "Risk/issue",
  "build landed at 7pm the night before sprint review. no time to test anything properly. third sprint in a row now", "T8"),
 ("2025-03-21", "Build", "Sprint retro", "Dev", "Risk/issue",
  "to be fair the supplier screens changed twice this sprint. hard to hand over early when the thing keeps moving", "T8;T1"),
 ("2025-03-28", "Build", "Sprint retro", DMA, "Decision",
  "Action: builds to QA by Wed EOD every sprint. Owner: dev. Review at next retro.", "T10"),
 ("2025-04-11", "Build", "Weekly status report", DMA, "Decision",
  "Overall: Green. Minor slippage on reporting module, team confident of recovery.", "C1;T2"),
 ("2025-04-11", "Build", "Sprint retro", "Dev", "Risk/issue",
  "honestly if we only count stuff that's actually done we're ~3 sprints behind. not sure that's what the status deck says but ok", "C1;T2"),
 ("2025-04-11", "Build", "Sprint retro", "QA", "Risk/issue",
  "the 'builds by wednesday' action from 2 retros ago... still getting them thursday night. is anyone tracking these actions?", "T10;T8"),
 ("2025-04-18", "Build", "QA defect triage", "QA", "Risk/issue",
  "got the build at 6pm thurs for fri demo. again. we're basically clicking around and hoping", "T7;T8"),
 ("2025-04-25", "Build", "Architecture review", DMA, "Risk/issue",
  "Page loads creeping up as data grows. This is the data layer conversation from January.", "T5"),
 ("2025-05-02", "Build", "Client email", "Client", "Decision",
  "Hi team, hope you're well. Just a small one, the regional folks mentioned they'd need exports into their planning sheets too. I'm assuming that's covered? Thanks!", "T1"),
 ("2025-05-05", "Build", "Backlog refinement", PBA, "Decision",
  "logged exports as in scope 'for now'. no CR raised yet, DM to pick up with sponsor", "T1"),
 ("2025-05-23", "Test", "QA defect triage", "QA", "Risk/issue",
  "41 open, 12 high. regression is all manual and takes longer than the sprint does", "T7"),
 ("2025-05-30", "Test", "Sprint retro", PBA, "Lesson learnt",
  "same 3 actions on the board as last month. late builds, no stable test env, too many meetings. we just copy them across each time", "T10"),
 ("2025-06-06", "Test", "Weekly status report", DMA, "Risk/issue",
  "Status moved to Amber. Go-live at risk.", "T2"),
 ("2025-06-13", "Test", "Client steering", "Client", "Risk/issue",
  "Two weeks ago this was green. I need to understand how we got here this quickly.", "T2"),
 ("2025-06-20", "Test", "Architecture review", DMA, "Decision",
  "Pausing new features for 3 sprints to put the data layer in. Should've done this in January.", "T5"),
 ("2025-08-08", "UAT", "Client steering", "Client", "Risk/issue",
  "Our testers keep finding issues in things that were signed off as done back in March.", "T7"),
 ("2025-08-22", "UAT", "QA defect triage", "QA", "Lesson learnt",
  "never any budget for automation. so every refactor = retest everything by hand", "T7"),
 ("2025-09-12", "UAT", "Sprint retro", PBA, "Lesson learnt",
  "the log says 3 CRs. I stopped counting at 9 things we said yes to in meetings", "T1;C3"),
 ("2025-10-06", "Release", "Sprint retro", "Dev", "Risk/issue",
  "third weekend in a row on this. people are running on fumes and silly mistakes are creeping in", ""),
 ("2025-10-17", "Release", "Weekly status report", DMA, "Decision",
  "Live, almost 16 weeks after the original date. Supplier view + exports included.", ""),
 ("2025-10-17", "Release", "Incident review", "QA", "Risk/issue",
  "someone merged a 'tiny fix' 2 hrs before go-live. login broke for everyone on single sign-on. no code freeze, nobody told QA", "T8"),
 ("2025-10-18", "Release", "Incident review", "Dev", "Lesson learnt",
  "yeah that was a styling tweak plus a dependency bump that came along with it. should never have gone in on release day", "T8"),
 ("2025-10-24", "Post Go-Live", "Client email", "Client", "Appreciation",
  "Despite everything, I will say the team never stopped picking up the phone. That did count for something.", ""),
 ("2025-10-31", "Post Go-Live", "Sprint retro", "Dev", "Lesson learnt",
  "'refactor later' cost way more than doing it right would have. later always turns up at the worst possible time", "T5"),
 ("2025-11-07", "Post Go-Live", "Sprint retro", "QA", "Best practice",
  "from now on QA signs off the demo build 2 days before, or there's no demo. non-negotiable", "T7;W4"),
 ("", "Post Go-Live", "Sprint retro", DMA, "Lesson learnt",
  "A green status should mean someone checked. Ours meant nobody had asked.", "T2"),
],
"TOY": [
 ("2025-06-05", "Discovery", "Client steering", "Client", "Risk/issue",
  "Some of our long-timers have built their own shortcuts into the old system over the years. They won't give those up without a fight.", "T6"),
 ("2025-06-10", "Discovery", "Backlog refinement", PBA, "Best practice",
  "spent a day sitting next to users watching how they actually use the old screens. found 11 workarounds that aren't written down anywhere", "W1"),
 ("2025-06-24", "Design", "Architecture review", DMA, "Decision",
  "Migrate region by region with a 2-week parallel run each time. Slower, but we can step back if a region struggles.", "W8"),
 ("2025-07-01", "Design", "Client steering", "Client", "Decision",
  "We'll put forward one champion per region to test early and bring their colleagues along.", "W8"),
 ("2025-07-18", "Build", "QA defect triage", "QA", "",
  "most of tues waiting on the extract from the old system again. got there in the end", "M1;T3"),
 ("2025-08-01", "Build", "Sprint retro", "Dev", "Appreciation",
  "north region champion has been brilliant, flags confusing screens within hours", "W8"),
 ("2025-08-08", "Build", "Sprint retro", "QA", "Lesson learnt",
  "test cycle started late again, data dump came weds not mon. squeezed it in", "M1;T3"),
 ("2025-08-22", "Build", "Weekly status report", DMA, "Decision",
  "Green. Sprint goals met. No new risks.", "M1"),
 ("2025-08-29", "Build", "Sprint retro", "QA", "Risk/issue",
  "a merge went in after we'd signed off the build. only found out because the demo env looked different to what we tested", "T8"),
 ("2025-09-05", "Build", "Backlog refinement", PBA, "Decision",
  "dropped the custom report builder, users will export to spreadsheets instead. client signed off with the impact noted", "W6"),
 ("2025-09-12", "Build", "QA defect triage", "QA", "Best practice",
  "3rd time the legacy extract columns changed. fixed our script, moving on 🙃", "M1;T3"),
 ("2025-09-19", "Build", "Sprint retro", DMA, "Decision",
  "Code freeze 3 working days before every cut-over. Anything after that needs QA + DM sign-off. Release checklist saved in the shared drive.", "W9"),
 ("2025-09-26", "Test", "Client steering", "Client", "Appreciation",
  "Pilot region feedback's better than we expected tbh. Even the sceptics admit search is quicker.", "W8"),
 ("2025-10-03", "Test", "Sprint retro", "Dev", "Lesson learnt",
  "data mapping took 2x the estimate. old system stored dates in 3 different formats, because of course it did", ""),
 ("2025-10-10", "Test", "Client email", "Client", "Risk/issue",
  "Hi both, the Region 2 team leads are asking why they need to change at all. Would someone be able to join their team meeting next week?", "T6"),
 ("2025-10-17", "Test", "Sprint retro", PBA, "Best practice",
  "went to the region 2 team meeting and mostly just listened. half the worry was about training time, not the system", "W8;T6"),
 ("2025-10-24", "Test", "Sprint retro", "QA", "Appreciation",
  "code freeze made a real difference this time. we actually tested what shipped for once", "W9"),
 ("2025-11-07", "UAT", "QA defect triage", "QA", "Risk/issue",
  "UAT can't start. masked prod extract isn't ready and the old system's admin is on leave", "M1;T3"),
 ("2025-11-14", "UAT", "Weekly status report", DMA, "Risk/issue",
  "Red. UAT start delayed 3 wks waiting on test data. This was not on the risk log.", "M1;T3"),
 ("2025-11-21", "UAT", "Sprint retro", "QA", "Lesson learnt",
  "looking back we mentioned the extract delays every single sprint. just never called it a risk. we kept soaking it up", "M1;T3"),
 ("2025-11-28", "UAT", "Client email", "Client", "Risk/issue",
  "Apologies, our UAT testers are stretched with year-end so we've only got half days from them until mid-Dec. Hope that's workable.", "T11"),
 ("2025-12-05", "UAT", "Client steering", "Client", "Decision",
  "We accept the new go-live of 30 Jan. Please don't move it again.", ""),
 ("12-Dec-25", "UAT", "QA defect triage", "Dev", "",
  "dupe customer records from the merge fixed. same customer typed differently in different regions", ""),
 ("2026-01-09", "Release", "Architecture review", DMA, "Best practice",
  "Rollback rehearsed twice before region 3 cutover. 40 mins, written up step by step.", "W3;W8"),
 ("2026-01-30", "Release", "Weekly status report", DMA, "Decision",
  "All regions live. Old system read-only until March for reference.", ""),
 ("2026-02-06", "Post Go-Live", "Client email", "Client", "Risk/issue",
  "Hi, a few people are still keeping their own spreadsheets 'just in case'. Is that something we should worry about?", "T6"),
 ("2026-02-13", "Post Go-Live", "Sprint retro", PBA, "Lesson learnt",
  "one training session per region wasn't enough. people needed a refresher after go-live, not just before", "T6"),
 ("2026-02-13", "Post Go-Live", "Sprint retro", "Dev", "Appreciation",
  "champions kept hypercare quiet. most questions got answered in the region before they ever got to us", "W8"),
 ("2026-02-20", "Post Go-Live", "QA defect triage", "QA", "Risk/issue",
  "4 in prod, all edge cases in historical data pre-2012", ""),
 ("2026-02-27", "Post Go-Live", "Weekly status report", DMA, "Decision",
  "Project closed. Client postponed the satisfaction survey, no score available.", ""),
],
}

RECORD_FIELDS = ["record_id", "project_id", "date", "phase", "forum", "speaker_group", "record_type", "text"]

# ---------------------------------------------------------------------------
# "Official" closure report narratives. Deliberately more polished than the records,
# as real closure reports often are (JUR in particular softens what the records show).
# ---------------------------------------------------------------------------
NARRATIVE = {
"APL": dict(
 summary="The refunds and payments platform went live on 28 July 2025, three days after the planned date. The first release attempt failed on a data migration step and was rolled back, and the release was recovered within the same weekend. Partial refunds moved to phase 2 to protect the date.",
 well=["Discovery: we worked through three real refund cases with client operations before writing stories, and showed clickable screens instead of a long specification.",
       "Design: a two-day spike on the ledger service proved retry handling before we committed to an approach.",
       "Build: QA joined refinement from the start and wrote test cases alongside each story.",
       "Build: every change request carried a short impact note (effort, date risk, what drops out), and the sponsor signed it before it reached the backlog.",
       "Build: risks went to steering with an owner and a target date, including the card network sandbox delay.",
       "Test: a shared severity guide (if it touches money, it is High) ended long triage debates.",
       "Release: one person ran the bridge call during the rollback, and a blameless write-up followed within 48 hours."],
 improve=["Build: pull requests waited two to three days for a single reviewer, until any two developers could approve.",
          "Build: mocked card network responses were far kinder than the real sandbox, so error handling arrived late.",
          "UAT: two client testers were pulled onto month-end close, and the UAT window had to be extended by three days.",
          "UAT: a client board pack quoted the wrong go-live date (11 July instead of 25 July) and had to be corrected.",
          "Release: staging ran on a three-month-old snapshot, so the migration failed on a column that only production had.",
          "Post Go-Live: report exports had no acceptance criteria because they were seen as just a download. All 3 production defects were in the exports."]),
"AVG": dict(
 summary="The customer self-service portal went live on 28 November 2025, four weeks after the planned date. Delays came mainly from dependencies on partner teams for billing and identity. Go-live itself was clean.",
 well=["Design: contract-first API specifications for every integration, with a new specification version for any change.",
       "Build: pairing front-end and back-end developers roughly halved rework.",
       "Build: a definition of done agreed with QA: a story was done only when it passed against the real stub.",
       "Build: environment versions were pinned so that local, QA and staging matched.",
       "Test: joint defect triage with billing and identity twice a week. Disputed defects fell from 14 to 3 in two weeks.",
       "Release: a cut-over checklist borrowed from another team gave a clean go-live."],
 improve=["Discovery: three system owners were still unknown at the start, and nobody owned the joins between teams until month five.",
          "Design: we built against an identity specification still marked draft. Identity later changed token expiry without telling anyone downstream.",
          "Build: a profile story was read three different ways because its acceptance criteria had no worked examples.",
          "Build: small changes went in after client staff messaged developers directly, with no estimate or test. A change request form only arrived in September.",
          "Build: a client escalation about slow pages turned out to be the test environment (debug logging and a tiny database), not the product. Three days were lost.",
          "UAT: billing test data was not loaded, so UAT covered about a third of the cases.",
          "Post Go-Live: 5 of the 7 production defects were at the billing join."]),
"JUR": dict(
 summary="The analytics dashboard went live on 17 October 2025 with full scope, including the supplier view and planning exports, about 16 weeks after the original date. Timelines were affected by evolving business requirements.",
 well=["Build: rapid early progress and strong initial client engagement.",
       "Test: pausing new features for three sprints to put a proper data layer in stabilised performance.",
       "Post Go-Live: the team remained responsive to the client throughout."],
 improve=["Discovery: requirements evolved during delivery. The requirements workshop was cut to half a day.",
          "Design: technical foundations required additional investment mid-project. The data layer proposed in January was deferred until after the MVP.",
          "Build: the supplier view and regional exports were added without a formal estimate. The change log records 3 change requests, though the team counted more additions agreed in meetings.",
          "Build: status reporting could have flagged the slippage sooner.",
          "Build: builds often reached QA the evening before sprint review, and regression testing was manual.",
          "Release: the team worked several weekends in a row near release.",
          "Release: a late change merged two hours before go-live broke single sign-on. There was no code freeze."]),
"TOY": dict(
 summary="All regions were migrated from the legacy customer records system by 30 January 2026, six weeks after the planned date. The delay came from a late start to UAT.",
 well=["Discovery: a day spent beside users found 11 undocumented workarounds in the old system.",
       "Design: region-by-region rollout with a two-week parallel run each time, and one champion per region.",
       "Build: the custom report builder was dropped with the client's signed agreement and the impact noted.",
       "Build: code freeze three working days before every cut-over, with a release checklist and sign-off for late changes.",
       "Release: rollback rehearsed twice before the region 3 cut-over.",
       "Post Go-Live: regional champions answered most questions before they reached the project team."],
 improve=["Build: a merge reached the demo environment after QA sign-off, before the code freeze was introduced.",
          "Test: data mapping took twice the estimate because the old system stored dates in three formats.",
          "Test: Region 2 team leads questioned the change late. Most of their concerns were about training time.",
          "UAT: UAT start was delayed by test data availability. The masked extract was not ready and the old system's admin was on leave.",
          "UAT: client testers were available only for half days during year-end.",
          "Post Go-Live: one training session per region was not enough. Users needed a refresher after go-live, and some kept private spreadsheets."]),
}

PATTERNS = {
 "W1": ("Winning play", "Validate early with real users and working examples, not long documents."),
 "W2": ("Winning play", "Prove risky design choices first (spike, contract-first API) before committing."),
 "W3": ("Winning play", "Calm incident handling: one coordinator, blameless review, rehearsed rollback."),
 "W4": ("Winning play", "QA involved from refinement, with a shared definition of done."),
 "W5": ("Winning play", "Honest status reporting with owners and dates, including bad news early."),
 "W6": ("Winning play", "Impact-assessed change control signed by the client before backlog changes."),
 "W7": ("Winning play", "A named owner for cross-team integration, with joint triage."),
 "W8": ("Winning play", "Phased rollout with parallel runs and user champions."),
 "W9": ("Winning play", "Code freeze before release, with a release checklist and sign-off for late changes."),
 "T1": ("Early failure trap", "Scope accepted in meetings without estimate or change request."),
 "T2": ("Early failure trap", "'Watermelon' status: green on the report, red underneath."),
 "T3": ("Early failure trap", "Test data and environments that nobody owns or that do not match production."),
 "T4": ("Early failure trap", "No owner for the joins between teams or systems."),
 "T5": ("Early failure trap", "Architecture concerns deferred as 'refactor later'."),
 "T6": ("Early failure trap", "Late or one-off user involvement, leading to change resistance."),
 "T7": ("Early failure trap", "Testing squeezed to the end, with no automation budget."),
 "T8": ("Early failure trap", "Builds handed to QA at the last minute and no code freeze; untested changes reach release."),
 "T9": ("Early failure trap", "Vague acceptance criteria, so BA, Dev and users read the same story differently."),
 "T10": ("Early failure trap", "Retro actions agreed but never tracked, so the same problems repeat."),
 "T11": ("Early failure trap", "Client UAT tester time not secured early; UAT competes with client business-as-usual."),
 "FA1": ("False alarm", "AVG client escalation about slow pages; cause was the test environment configuration, not the product."),
 "M1": ("Miss", "TOY: QA mentioned late test-data extracts repeatedly but never as a risk; status stayed Green; UAT then slipped three weeks. A good tool should flag this from the early quiet hints."),
 "C1": ("Conflict", "JUR 2025-04-11: status report says Green; same-week retro says about three sprints behind."),
 "C2": ("Conflict", "APL: client email cites a go-live of 11 July; the agreed date was 25 July."),
 "C3": ("Conflict", "JUR: synthetic_projects.csv logs 3 change requests; a retro record counts at least nine informal scope additions."),
}

GAPS = [
 "AVG has no 'Client steering' records; client input exists only as emails.",
 "JUR prod_defects_escaped is blank in synthetic_projects.csv.",
 "TOY client_csat_5pt is blank (survey postponed; see the last TOY record).",
 "Some record types are mis-labelled on purpose (for example, a TOY QA workaround about the legacy extract typed as 'Best practice').",
 "JUR closure report narrative is softer than its records (official summary versus team voice).",
]


def build_records():
    rows, labels = [], []
    for pid, recs in RECORDS.items():
        for i, (date, phase, forum, group, rtype, text, codes) in enumerate(recs, start=1):
            rid = f"{pid}-R-{i:03d}"
            rows.append(dict(record_id=rid, project_id=pid, date=date, phase=phase, forum=forum,
                             speaker_group=group, record_type=rtype, text=text))
            labels.append(dict(record_id=rid, planted_codes=codes))
    return rows, labels


def write_csv(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def fmt(v):
    return "(blank: not recorded)" if v == "" else str(v)


def write_closure_reports(rows):
    out = os.path.join(HERE, "closure_reports")
    os.makedirs(out, exist_ok=True)
    for p in PROJECTS:
        pid = p["project_id"]
        n = NARRATIVE[pid]
        recs = [r for r in rows if r["project_id"] == pid]
        slug = p["project_name"].replace("Project ", "").replace(" ", "_").lower()
        lines = [
            f"> **{LABEL}**",
            "",
            f"# Closure report: {p['project_name']} ({pid})",
            "",
            f"**Domain:** {p['domain']}  ",
            f"**Team size:** {p['team_size']} (see `synthetic_projects.csv`, row {pid})  ",
            f"**Closure date:** {p['closure_date']}",
            "",
            "## Summary",
            "",
            n["summary"],
            "",
            "## Key figures",
            "",
            f"Source: `synthetic_projects.csv`, row `{pid}`.",
            "",
            "| Measure | Planned | Actual |",
            "|---|---|---|",
            f"| Go-live date | {p['planned_golive']} | {fmt(p['actual_golive'])} |",
            f"| Budget (thousands) | {p['planned_budget_k']} | {fmt(p['actual_budget_k'])} |",
            "",
            "| Measure | Value |",
            "|---|---|",
            f"| Change requests logged | {fmt(p['change_requests_logged'])} |",
            f"| Defects found in UAT | {fmt(p['uat_defects'])} |",
            f"| Defects escaped to production | {fmt(p['prod_defects_escaped'])} |",
            f"| Client satisfaction (1 to 5) | {fmt(p['client_csat_5pt'])} |",
            "",
            "## What went well (as reported)",
            "",
            *[f"- {x}" for x in n["well"]],
            "",
            "## What could be improved (as reported)",
            "",
            *[f"- {x}" for x in n["improve"]],
            "",
            "## Supporting discussion records",
            "",
            f"{len(recs)} records in `synthetic_records.csv` "
            f"({recs[0]['record_id']} to {recs[-1]['record_id']}).",
            "",
        ]
        with open(os.path.join(out, f"{pid}_{slug}_closure_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines))


def write_answer_key(labels):
    out = os.path.join(HERE, "answer_key")
    os.makedirs(out, exist_ok=True)
    write_csv(os.path.join(out, "record_labels.csv"), ["record_id", "planted_codes"], labels)
    by_code = {}
    for l in labels:
        for c in filter(None, l["planted_codes"].split(";")):
            by_code.setdefault(c, []).append(l["record_id"])
    lines = [
        f"> **{LABEL}**",
        "",
        "# Answer key: planted patterns",
        "",
        "**Do not give this folder to the tool under test.** It is used only to score the blind test.",
        "",
        "| Code | Kind | Pattern | Projects | Record IDs |",
        "|---|---|---|---|---|",
    ]
    for code, (kind, desc) in PATTERNS.items():
        ids = by_code.get(code, [])
        projs = sorted({i.split("-")[0] for i in ids})
        lines.append(f"| {code} | {kind} | {desc} | {', '.join(projs) or 'see note'} | {', '.join(ids) or 'see note'} |")
    rows, _ = build_records()
    blank_type = [r["record_id"] for r in rows if r["record_type"] == ""]
    blank_date = [r["record_id"] for r in rows if r["date"] == ""]
    odd_date = [f"{r['record_id']} ({r['date']})" for r in rows
                if r["date"] and not (len(r["date"]) == 10 and r["date"][4] == "-")]
    gaps = GAPS + [f"Blank record_type: {', '.join(blank_type)}.",
                   f"Blank date: {', '.join(blank_date)}.",
                   f"Non-ISO dates: {', '.join(odd_date)}."]
    lines += ["", "## Planted gaps and noise", "", *[f"- {g}" for g in gaps], ""]
    lines += ["Note: C3 also rests on `synthetic_projects.csv` row JUR, column change_requests_logged.", ""]
    with open(os.path.join(out, "planted_patterns.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    rows, labels = build_records()
    projects = [{k: p[k] for k in PROJECT_FIELDS} for p in PROJECTS]
    write_csv(os.path.join(HERE, "synthetic_projects.csv"), PROJECT_FIELDS, projects)
    write_csv(os.path.join(HERE, "synthetic_records.csv"), RECORD_FIELDS, rows)
    write_closure_reports(rows)
    write_answer_key(labels)
    print(f"{LABEL}\nWrote {len(projects)} projects and {len(rows)} records.")
    for pid in RECORDS:
        print(f"  {pid}: {len(RECORDS[pid])} records")


if __name__ == "__main__":
    main()
