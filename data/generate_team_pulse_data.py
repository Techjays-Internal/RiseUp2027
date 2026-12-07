# Synthetic, anonymized team-pulse sample data for the Rise Up bootcamp. No real people or teams.
# 7 squads x 6 two-week sprints (Sep 14 - Dec 4, 2026), 5 risk families, anonymized pulse comments.
import csv, random, datetime, os, sys
random.seed(7)
OUT = sys.argv[1]
S1 = datetime.date(2026, 9, 14)
SQ = [("Avengers","UPI payments app","India",(2,5,1),"Healthy benchmark"),
      ("Batman","Insurance claims portal","US (night overlap)",(2,6,1),"Risks ignored, burnout builds"),
      ("Hulk","Hospital EMR module","India",(2,4,1),"Role confusion after PO change"),
      ("Tom & Jerry","Festive-sale checkout","India",(2,5,1),"QA vs Product friction"),
      ("Ant-Man","Bank KYC platform","UK",(2,5,1),"Quiet disengagement"),
      ("Simba","Logistics tracking app","India",(2,5,1),"Recovered after retro reset"),
      ("Flash","Retail analytics dashboard","US (chosen night shift)",(1,5,1),"False alarm: late hours by choice")]
# committed, completed, after_hours_pct, leave_cancelled, q_workload,
# pulse_response_pct, risks_ideas_raised, q_risk_heard, ticket_pingpong_pct, q_role_match,
# late_involvement_pct, blame_phrases, q_brought_in_early, one_on_ones_held_pct, q_growth   (stored as scope_changed_pct = (100 - one_on_ones_held_pct) / 2, q_goal_clear)
P = {
"Avengers":[(30,29,8,0,4.2,100,4,4.2,3,4.2,6,0,4.2,100,4.0),(30,28,9,0,4.1,100,5,4.1,4,4.1,8,0,4.1,100,4.0),(32,31,12,0,4.0,88,4,4.2,3,4.2,7,1,4.2,75,3.9),
            (30,30,10,0,4.1,100,4,4.1,4,4.1,6,0,4.1,100,4.0),(28,27,7,0,4.2,88,3,4.2,2,4.2,9,0,4.2,100,4.1),(30,29,9,0,4.2,100,4,4.2,3,4.2,6,0,4.2,100,4.1)],
"Batman":[(32,30,12,0,3.9,100,5,3.9,4,3.9,8,0,3.9,100,3.8),(34,33,18,0,3.5,100,6,3.3,5,3.8,9,0,3.8,89,3.7),(36,36,28,1,3.1,89,3,2.8,6,3.7,10,1,3.6,67,3.5),
          (40,38,35,2,2.7,78,2,2.6,6,3.6,12,1,3.4,56,3.3),(34,24,38,2,2.5,67,1,2.5,7,3.5,14,2,3.2,44,3.1),(30,22,30,0,2.8,67,1,2.7,6,3.6,12,1,3.3,56,3.2)],
"Hulk":[(26,25,10,0,4.0,100,4,4.0,4,4.0,8,0,3.9,100,3.9),(26,22,11,0,3.8,100,4,3.7,12,3.3,12,1,3.6,86,3.6),(26,18,13,0,3.6,86,3,3.5,20,2.7,15,1,3.4,57,3.2),
        (24,17,12,0,3.5,86,3,3.4,22,2.6,15,2,3.3,57,3.0),(24,19,11,0,3.5,86,3,3.5,18,2.8,13,1,3.4,71,3.2),(24,20,10,0,3.6,100,4,3.6,14,3.1,10,1,3.5,86,3.4)],
"Tom & Jerry":[(28,27,11,0,3.9,100,4,3.9,4,3.9,8,0,3.9,100,3.8),(30,26,14,0,3.7,100,4,3.7,5,3.8,18,2,3.4,88,3.8),(32,24,19,0,3.4,88,4,3.5,6,3.7,30,3,2.8,88,3.7),
               (34,23,24,1,3.1,88,3,3.4,7,3.6,35,4,2.5,75,3.6),(30,24,18,0,3.3,88,4,3.5,6,3.7,22,2,3.0,88,3.7),(28,26,13,0,3.6,100,4,3.7,5,3.8,12,1,3.5,100,3.8)],
"Ant-Man":[(28,27,10,0,3.8,100,4,3.9,4,3.9,8,0,3.9,100,3.6),(28,28,12,0,3.7,100,3,3.6,4,3.9,8,0,3.8,75,3.4),(28,27,14,0,3.7,88,2,3.4,5,3.8,9,0,3.8,63,3.2),
           (28,28,16,0,3.6,75,1,3.2,4,3.8,8,0,3.8,50,3.0),(28,27,18,1,3.6,63,1,3.1,5,3.8,9,0,3.7,38,2.8),(28,28,20,1,3.5,38,0,2.9,4,3.9,8,0,3.8,38,2.6)],
"Flash":[(26,25,30,0,4.1,100,4,4.0,4,4.1,8,0,4.0,100,4.0),(26,26,31,0,4.2,100,4,4.1,3,4.0,7,0,4.1,100,4.1),(28,27,29,0,4.0,86,4,4.1,4,4.1,9,0,4.0,100,4.0),
          (28,28,32,0,4.1,100,5,4.2,3,4.0,8,0,4.1,100,4.1),(26,26,30,0,4.0,100,4,4.0,4,4.1,6,0,4.0,86,4.0),(28,27,31,0,4.1,100,4,4.1,3,4.2,8,0,4.1,100,4.0)],
"Simba":[(26,18,22,1,3.2,88,3,3.0,16,2.9,30,3,2.8,63,3.3),(26,19,24,1,3.0,88,3,2.9,18,2.8,32,4,2.6,63,3.2),(26,20,20,0,3.1,88,3,3.0,15,3.0,28,3,2.9,75,3.3),
         (24,22,14,0,3.5,100,4,3.6,8,3.6,14,1,3.5,88,3.6),(26,25,11,0,3.8,100,5,3.9,5,3.9,9,0,3.9,100,3.8),(28,27,9,0,4.0,100,5,4.1,4,4.1,6,0,4.1,100,4.0)],
}
POOL = {
 "burnout":["Would be nice if the client calls could end a little earlier","Hoping to take my planned leave next sprint, if the release allows",
            "Will the next deployment also be on a weekend?","It would help if weekend deployments could be avoided"],
 "disengagement":["Shared the timeline concern earlier, maybe we can look at it again","Not sure if the points from last time were picked up",
                  "Sprint was okay","Nothing specific","ok","No comments","Same as last sprint"],
 "role":["Would like to understand where my role is heading","Hoping to get back to automation work at some point",
         "Would help to know whose priority to follow when they differ","Maybe we can confirm who signs off UAT going forward"],
 "friction":["It would help to get the stories a little earlier","Would be good to be part of the discussion from the start",
             "Juggling a few things at once, managing","Build came in on the last day, we tried our best"],
 "focus":["Priorities changed a couple of times this sprint","Would help if the sprint goal stays the same till the end",
           "Not sure what we are aiming for this sprint"],
 "positive":["Pairing with QA during development saved a lot of rework","PO clarified everything in grooming, smooth sprint",
             "Demo went well, client appreciated the team","Good sprint, standups were short and useful"],
 "reset":["New working agreement is helping, QA joins grooming now","Definition of Ready is making stories much clearer"],
}
SPECIAL = {("Ant-Man",6):"Just checking, is the hike cycle on time this year?",
           ("Batman",2):"Shared a concern about the new target, will try our best",
           ("Batman",5):"Managed to finish, though had to adjust some personal plans",
           ("Hulk",2):"Still getting used to how the new PO works",
           ("Tom & Jerry",4):"Build came in late evening before release day, but we managed",
           ("Simba",4):"Retro reset: agreed a Definition of Ready and QA in grooming"}
b = lambda v, good, bad, low_good=True: (0 if v <= good else 100 if v > bad else 50) if low_good else (0 if v >= good else 100 if v < bad else 50)
st = lambda x: "At risk" if x >= 55 else "Watch" if x >= 30 else "Healthy"
EXITS = {("Batman",6):1, ("Avengers",5):1}  # ground truth: resignations that sprint
def noisy(r):
    c,d,ah,lc,qw,resp,ri,qr,pp,qro,late,bl,qe,oo,qg = r
    q = lambda x: round(min(5, max(1, x + random.gauss(0, .12))), 1)
    p = lambda x: max(0, x + random.randint(-2, 2))
    return (c,d,p(ah),lc,q(qw),resp,ri,q(qr),p(pp),q(qro),p(late),bl,q(qe),oo,q(qg))
for k in P: P[k] = [noisy(r) for r in P[k]]
sprints, fb, snap, n = [], [], [], 0
for sq, proj, cl, (qa, eng, pm), pat in SQ:
    size, hist, base = qa + eng + pm, [], P[sq][0][6]
    for i, r in enumerate(P[sq]):
        c, d, ah, lc, qw, resp, ri, qr, pp, qro, late, bl, qe, oo, qg = r
        s = i + 1; start = S1 + datetime.timedelta(weeks=2 * i)
        avg = sum(hist[-3:]) / len(hist[-3:]) if hist else d
        hist.append(d)
        sprints.append(dict(squad=sq, sprint=f"S{s}", start=start.isoformat(), end=(start + datetime.timedelta(days=11)).isoformat(),
            team_size=size, committed_pts=c, completed_pts=d, velocity_swing_pct=round(100 * (d - avg) / avg),
            after_hours_msgs_pct=ah, leave_cancelled=lc, q_workload=qw, pulse_response_pct=resp, risks_ideas_raised=ri,
            q_risk_heard=qr, ticket_pingpong_pct=pp, q_role_match=qro, late_involvement_pct=late, blame_phrases=bl,
            q_brought_in_early=qe, scope_changed_pct=round((100 - oo) / 2), q_goal_clear=qg, resignations=EXITS.get((sq, s), 0)))
        fam = dict(
            burnout=round((b(ah - P[sq][0][2],5,15) + b(lc,0,1) + b(qw,3.8,3.0,False)) / 3),
            disengagement=round((b(resp,85,60,False) + b(100*ri/base,80,50,False) + b(qr,3.8,3.0,False)) / 3),
            role_ambiguity=round((b(pp,5,15) + b(qro,3.8,3.0,False)) / 2),
            friction=round((b(late,10,25) + b(bl,0,2) + b(qe,3.8,3.0,False)) / 3),
            focus=round((b(round((100 - oo) / 2),10,25) + b(qg,3.8,3.0,False)) / 2))
        overall = round(sum(fam.values()) / 5)
        row = dict(squad=sq, sprint=f"S{s}"); row.update({f"{k}_risk": v for k, v in fam.items()})
        row.update(after_hours_fixed_threshold_band=b(ah,10,25), overall_risk=overall, overall_status=st(overall), top_family=max(fam, key=fam.get) if max(fam.values()) >= 50 else "none")
        snap.append(row)
        roles = ["QA"]*qa + ["Eng"]*eng + ["Product"]*pm; random.shuffle(roles)
        themes = [k.split("_")[0] if k != "role_ambiguity" else "role" for k, v in fam.items() if v >= 50 for _ in range(3)]
        if sq == "Simba" and s >= 4: themes += ["reset"]*2
        themes += ["positive"] * (3 if overall < 30 else 1)
        for k, role in enumerate(roles[:round(size * resp / 100)]):
            n += 1
            if k == 0 and (sq, s) in SPECIAL: txt, th = SPECIAL[(sq, s)], "signal"
            else: th = random.choice(themes); txt = random.choice(POOL[th])
            fb.append(dict(comment_id=f"F{n:03d}", squad=sq, sprint=f"S{s}", role=role, theme=th, comment=txt))
# --- Flavour pass: real people don't type the same words. A separate RNG rewords each comment,
# so the scores and the theme of every comment stay exactly the same.
VARIANTS = {
 "burnout":["Will the next deployment also be on a weekend?","it would be nice if weekend deployments can be avoided",
   "Client calls at 10 PM are becoming the norm, can we check on that","Hoping to take the planned leave next sprint, if release allows",
   "bit stretched this sprint","Can we plan releases on weekdays going forward?","Late calls most days, managing for now",
   "Any chance the release can move to a Thursday?","Need to plan some time off soon, will discuss","its been a long two weeks tbh",
   "Would help if the US calls are rotated","Sunday prod push again.. hope this is the last one for a while"],
 "disengagement":["Shared the timeline concern earlier, maybe we can revisit","Not sure if the points from last retro were picked up",
   "Sprint was okay","nothing specific","ok","No comments","Same as last sprint","NA","fine","-","all good I guess",
   "Already mentioned in the last retro","Nothing new to add","no major issues"],
 "role":["Would like to understand where my role is heading","Hoping to get back to automation at some point",
   "Would help to know whose priority to follow when they differ","Maybe we can confirm who signs off UAT going forward",
   "Not very clear on what is expected from me after the reorg","Doing a bit of everything these days",
   "Can we get clarity on who owns the release notes?","PO and BA gave slightly different asks, sorted it out somehow",
   "Would be good to revisit the RACI once","Mostly doing manual testing now, would like to discuss",
   "who decides scope changes now? bit confusing","Not sure if this falls under my role, did it anyway",
   "New PO has a different way of working, still figuring it out","Can we have a quick sync on roles?"],
 "friction":["It would help to get stories a little earlier","Would be good to be in the discussion from the start",
   "Juggling a few things at once, managing","Build came in on the last day, we tried our best","QA got the build late again",
   "Testing window was very short this time","Can dev share builds by mid-sprint?","Requirements changed after dev started, some rework",
   "Found out about the change only in standup","Would help if QA is part of grooming","Last-minute fixes again before demo",
   "Handover between dev and QA can be smoother","bugs bounced back and forth a lot this sprint","Story was not ready when picked up",
   "Some confusion on acceptance criteria","Dependencies with the other team slowed us down","A bit of back and forth on the API contract",
   "Not sure who was supposed to update the ticket","UAT feedback came very late","We could sync better before code freeze"],
 "focus":["Priorities changed a couple of times this sprint","Would help if the sprint goal stays the same till the end",
   "Not sure what we are aiming for this sprint","New items keep coming in after planning","Can we freeze scope after planning?",
   "Started three things, finished one","Client asks came in mid-sprint again","What's the main goal this sprint? bit unclear",
   "Lot of context switching this time","Plan changed on day 3, had to redo estimates","Would be good to know what is top priority",
   "Too many urgent items, everything is P1","Sprint goal got lost somewhere in between","Could we park new requests till next sprint?",
   "Not sure which story matters most for the demo","Scope keeps growing, hope we can discuss in planning"],
 "positive":["Good sprint","Smooth sprint 👍","PO clarified everything in grooming","Pairing with QA saved a lot of rework",
   "Demo went well, client was happy","Standups were short and useful","Nice teamwork this time","No issues, all good",
   "Thanks to the team for covering during my leave","Good collaboration with the design team","Release went without any hiccups",
   "Clear priorities this sprint, helped a lot","Enjoyed working on the new feature","Retro actions are actually being followed",
   "Client appreciated the quick turnaround","Good support from the lead","Happy with how the sprint went",
   "Well planned sprint","Nothing to complain","Testing went smoothly","great sprint, team was very supportive",
   "Learnt a lot this sprint","Estimates were realistic this time","Good energy in the team","Grooming sessions are helping",
   "Code reviews were quick","Felt heard in the planning meeting","Liked the new board setup","All good from my side",
   "Smooth handover from dev","Good one!","Demo prep was easy this time","The team helped me ramp up fast","sprint was good",
   "Everything on track","Got time to fix tech debt, nice","Happy with the progress","Positive sprint overall","Nice to see the burndown on track",
   "Good clarity from the PO","Team lunch was fun","Pair programming sessions were useful"],
 "reset":["New working agreement is helping, QA joins grooming now","Definition of Ready is making stories much clearer",
   "Grooming with QA in the room is so much better","Stories are coming in clearer now","The retro changes are working",
   "Fewer surprises this sprint","Much better than the last few sprints","Feels like we are finally on the same page",
   "DoR checklist is really helping","Less rework now that QA is involved early"],
}
STYLE = [lambda t: t, lambda t: t, lambda t: t, lambda t: t.lower(), lambda t: t.rstrip(".!?"), lambda t: t + ".",
         lambda t: t.rstrip(".!?") + " :)", lambda t: t.rstrip(".!?") + ".."]
_r = random.Random(2026); _decks = {}
for row in fb:
    th = row["theme"]
    if th not in VARIANTS: continue
    if not _decks.get(th): _decks[th] = _r.sample(VARIANTS[th], len(VARIANTS[th]))
    txt = _decks[th].pop()
    used = {x["comment"] for x in fb if x is not row and x["comment"]}
    for _ in range(10):
        sty = STYLE if th in ("positive", "reset") else STYLE[:-2] + STYLE[-1:]
        cand = _r.choice(sty)(txt)
        if cand not in used: txt = cand; break
    row["comment"] = txt
def w(name, rows):
    with open(os.path.join(OUT, name), "w", newline="") as fh:
        cw = csv.DictWriter(fh, fieldnames=list(rows[0])); cw.writeheader(); cw.writerows(rows)
w("squads.csv", [dict(squad=a, project=b_, client_location=c, qa=d[0], eng=d[1], product=d[2], pattern_for_facilitators=e) for a,b_,c,d,e in SQ])
w("sprints.csv", sprints); w("feedback.csv", fb); w("signal_snapshot.csv", snap)
for s in snap: print(s["squad"], s["sprint"], s["burnout_risk"], s["disengagement_risk"], s["role_ambiguity_risk"], s["friction_risk"], s["focus_risk"], s["overall_risk"], s["overall_status"], s["top_family"])
print(len(fb))
