/* Forkcast blueprint deck — Techjays house style (pptxgenjs).
 * Build:  cd docs/deck && npm install && node build_deck.js
 * Source of truth for the words: docs/forkcast-blueprint.md
 * Layout 13.33 x 7.5. Hex colours have no '#'. Never share an options object across add* calls.
 */
const pptxgen = require("pptxgenjs");
const p = new pptxgen();
p.layout = "LAYOUT_WIDE";
p.title = "Forkcast — blueprint";

/* ==== CONFIG ============================================================== */
const CFG = {
  date: "December 2026",
  outfile: "../Forkcast-Blueprint.pptx",
  // Google Sans / Poppins are not installed on this Mac; Arial renders the same everywhere.
  font: "Arial",
  logo: "logo.png", logoWhite: "logo_white.png", bird: "bird.png", birdWhite: "bird_white.png",
};
const FOOTER = "Internal    ·    Techjays Rise Up 2027    ·    Forkcast blueprint";
const CORE = 9, APX = 9;

/* ==== PALETTE + TYPE ===================================================== */
const INK="141414", MUT="6B7280", LINE="E7E7EC", WHITE="FFFFFF", DARK="141B2E", LBL="424B5B";
const C1="6870F8", C2="E3A03C", C3="1FA98A", PAL=[C1,C2,C3];
const C1L="C3C7FB", C3L="AEE4D7", SG="9098A6", SOFT="F6F7FB";
const SANS=CFG.font;
const LX=0.75, RX=12.58, CW=11.83;

/* ==== ENGINE ============================================================= */
function base(s, dark){
  s.background = { color: dark ? DARK : WHITE };
  const mark = dark ? CFG.birdWhite : CFG.bird;
  s.addImage({ path: mark, x: 11.25, y: -0.62, w: 3.1, h: 2.816, transparency: 90 });
  s.addImage({ path: mark, x: LX, y: 7.06, w: 0.17, h: 0.154 });
  s.addText(FOOTER, { x: LX+0.28, y: 7.02, w: 9, h: 0.3, fontFace: SANS, fontSize: 9.5,
    color: dark ? "8891A6" : "7A828E", charSpacing: 0.3, margin: 0 });
  return s;
}
const slide = () => base(p.addSlide(), false);
const darkSlide = () => base(p.addSlide(), true);

function mono(s, o){
  s.addText(o.t, { x:o.x, y:o.y, w:o.w, h:o.h||0.34, fontFace:SANS, fontSize:o.sz||11.5,
    color:o.c||LBL, bold:o.b||false, align:o.a||"left",
    charSpacing:o.cs!=null?o.cs:0.4, margin:0, valign:o.v||"top" });
}
function topbar(s, label, marker){
  mono(s, { t:label, x:LX, y:0.6, w:8, sz:13, c:INK, cs:0.8 });
  mono(s, { t:marker, x:RX-4, y:0.62, w:4, sz:11.5, c:MUT, a:"right" });
}
const core = n => String(n).padStart(2,"0") + "  /  " + String(CORE).padStart(2,"0");
const apx = n => "APPENDIX  ·  A" + n + " / A" + APX;

function headline(s, text, y, sz){
  const lines = text.split("\n").length;
  const size = sz || 34;
  s.addText(text, { x: LX-0.02, y, w: 11.2, h: lines*(size+8)/72 + 0.15, fontFace: SANS,
    fontSize: size, bold: true, color: INK, margin: 0, lineSpacing: size + 6, valign: "top" });
}
// lines a "lead — desc" row needs (conservative Arial estimate, bold lead counted wider)
function rowLines(w, lead, desc, size){
  const cpi = 11.5 * 12 / size;
  const len = lead.length * 1.05 + (desc ? desc.length + 5 : 0);
  return Math.max(1, Math.ceil(len / ((w - 0.26) * cpi)));
}
// square + "bold lead — muted description"
function drow(s, x, y, w, lead, desc, col, size, h){
  s.addShape(p.ShapeType.rect, { x, y:y+0.06, w:0.1, h:0.1, fill:{color:col}, line:{type:"none"} });
  s.addText([{text:lead,options:{bold:true,color:INK}},
             {text:desc?"  —  "+desc:"",options:{color:MUT}}],
    { x:x+0.26, y, w:w-0.26, h, fontFace:SANS, fontSize:size, margin:0,
      lineSpacingMultiple:1.1, valign:"top" });
}
// a list of rows with uniform spacing (every row gets the height of the tallest)
function drows(s, x, y, w, rows, col, gap, sz){
  const size = sz || 12;
  const lines = Math.max(...rows.map(r => rowLines(w, r[0], r[1], size)));
  const h = lines * size * 1.25 / 72 + 0.06;
  rows.forEach((r,i) => drow(s, x, y + i*(h + (gap==null?0.2:gap)), w, r[0], r[1], r[2]||col, size, h));
}
// borderless table with hairlines under each row; rowH in inches (header first)
function table(s, x, y, colW, header, rows, fs, rowH){
  const size = fs || 11.5;
  const hb = [{type:"none"},{type:"none"},{type:"solid",pt:1,color:"C9CDD6"},{type:"none"}];
  const data = [header.map(h => ({ text:h.toUpperCase(),
    options:{ bold:true, color:LBL, fontSize:10.5, charSpacing:0.5, valign:"bottom", border:hb.map(b=>({...b})) } }))];
  rows.forEach(r => data.push(r.map((c,i) => ({ text:c, options:{ bold:i===0, color:i===0?INK:LBL, valign:"middle",
    border:[{type:"none"},{type:"none"},{type:"solid",pt:0.75,color:LINE},{type:"none"}] } }))));
  s.addTable(data, { x, y, w: colW.reduce((a,b)=>a+b,0), colW, fontFace:SANS, fontSize:size,
    margin:[0.06,0.14,0.06,0], rowH, lineSpacingMultiple:1.1 });
}
// boxed node for the architecture diagram
function node(s, x, y, w, h, title, desc, fill){
  s.addShape(p.ShapeType.rect, { x, y, w, h, fill:{color: fill || WHITE},
    line: fill ? {type:"none"} : {color:"D9DCE3", width:1} });
  s.addText(title, { x:x+0.16, y:y+0.12, w:w-0.3, h:0.32, fontFace:SANS, fontSize:13, bold:true, color:INK, margin:0 });
  s.addText(desc, { x:x+0.16, y:y+0.46, w:w-0.3, h:h-0.52, fontFace:SANS, fontSize:11, color:LBL, margin:0,
    lineSpacingMultiple:1.12, valign:"top" });
}
function arrow(s, x, y, w, both){
  s.addShape(p.ShapeType.line, { x, y, w, h:0, line:{ color:"8A92A2", width:1.25,
    endArrowType:"triangle", beginArrowType: both ? "triangle" : "none" } });
}

/* ======================================================================== */
/* CORE DECK                                                                 */
/* ======================================================================== */

/* --- 1. COVER ----------------------------------------------------------- */
let s = slide();
s.addImage({ path: CFG.logo, x: LX, y: 0.55, w: 1.5, h: 0.328 });
mono(s, { t: CFG.date, x: RX-6, y: 0.6, w: 6, sz: 12.5, c: LBL, a: "right" });
mono(s, { t: "RISE UP 2027   ·   ENGINEERING TRACK   ·   BLUEPRINT", x: LX, y: 3.0, w: 11, sz: 12, c: C1, cs: 1 });
s.addText("Forkcast", { x: LX-0.05, y: 3.35, w: 10.5, h: 1.25, fontFace: SANS,
  fontSize: 72, bold: true, color: INK, margin: 0 });
s.addText("The health agent that speaks up before you ask.", { x: LX, y: 4.7, w: 11, h: 0.6,
  fontFace: SANS, fontSize: 24, color: MUT, margin: 0 });
mono(s, { t: "Personal health agent   ·   Gemini 4 Live   ·   Google ADK   ·   Tapu Sutradhar", x: LX, y: 5.65, w: 11.5, sz: 12.5, c: LBL, cs: 0.4 });

/* --- 2. EXECUTIVE SUMMARY ---------------------------------------------- */
s = slide();
topbar(s, "Executive Summary", core(2));
headline(s, "A health agent that sees your\nplate and speaks first.", 1.45, 36);
s.addText([
  { text: "Point your phone at a meal and Forkcast names the food and speaks a calorie range, using " },
  { text: "Gemini 4 Live's proactive video", options:{ color:C1, bold:true } },
  { text: ". Through the day it " },
  { text: "nudges you about meal gaps, water and how you feel after eating", options:{ color:C1, bold:true } },
  { text: " — and stays quiet the rest of the time." },
], { x: LX, y: 3.3, w: 10.2, h: 1.2, fontFace: SANS, fontSize: 15.5, color: MUT, margin: 0, lineSpacingMultiple: 1.3, valign:"top" });
s.addShape(p.ShapeType.line, { x: LX, y: 5.0, w: CW, h: 0, line: { color: LINE, width: 1 } });
const kpis = [["4","Ways in: video, photo, label, voice"],["3","Proactive nudges"],["3 weeks","Frameworks → harness → evals"],["1","Command runs every eval"]];
const kw = (CW - 3*0.4) / 4;
kpis.forEach((k,i) => {
  const x = LX + i*(kw+0.4);
  s.addText(k[0], { x, y:5.3, w:kw, h:0.7, fontFace:SANS, fontSize:34, bold:true, color:INK, margin:0 });
  s.addShape(p.ShapeType.rect, { x, y:6.2, w:0.1, h:0.1, fill:{color:PAL[i%3]}, line:{type:"none"} });
  mono(s, { t:k[1], x:x+0.24, y:6.12, w:kw-0.24, h:0.55, sz:12, c:LBL, b:true, cs:0.2 });
});

/* --- 3. THE PROBLEM ----------------------------------------------------- */
s = slide();
topbar(s, "The Problem", core(3));
headline(s, "Food tracking is manual,\nand health apps wait.", 1.45, 36);
const probs = [
  ["01","Logging is tedious","Typing every meal and guessing portions takes effort, so people stop logging."],
  ["02","Apps are reactive","They wait to be opened. A long gap without food or water goes unnoticed."],
  ["03","Feelings aren't linked","How you feel after a meal is rarely written down next to what you ate."],
];
const pcw = (CW - 2*0.6)/3, pcy = 3.65;
probs.forEach((m,i) => {
  const x = LX + i*(pcw+0.6);
  if (i>0) s.addShape(p.ShapeType.line, { x:x-0.3, y:pcy, w:0, h:2.4, line:{color:LINE, width:1} });
  s.addText(m[0], { x:x-0.03, y:pcy, w:2, h:0.55, fontFace:SANS, fontSize:28, bold:true, color:PAL[i], margin:0 });
  s.addText(m[1], { x, y:pcy+0.75, w:pcw, h:0.45, fontFace:SANS, fontSize:19, bold:true, color:INK, margin:0 });
  s.addText(m[2], { x, y:pcy+1.3, w:pcw-0.1, h:1.1, fontFace:SANS, fontSize:14, color:MUT, margin:0, lineSpacingMultiple:1.25, valign:"top" });
});

/* --- 4. THE SOLUTION ---------------------------------------------------- */
s = slide();
topbar(s, "The Solution", core(4));
headline(s, "Four ways in, three nudges", 1.45, 34);
mono(s, { t: "At a glance — full detail in the appendix", x: LX, y: 2.2, w: 9, sz: 12.5, c: LBL, cs: 0.2 });
const sols = [
  { n:"01", name:"See", tag:"Live video, photos and labels.", col:C1,
    sum:"Hover your phone over the plate and Forkcast names each food and speaks a calorie range. Photos and nutrition labels work too.",
    badge:"GEMINI 4 LIVE · PROACTIVE VIDEO" },
  { n:"02", name:"Talk", tag:"Voice for everything.", col:C3,
    sum:"Log a glass of water, ask what you ate today, or answer a check-in without touching the screen.",
    badge:"NATIVE AUDIO · HANDS-FREE" },
  { n:"03", name:"Nudge", tag:"Speaks first, rarely.", col:C2,
    sum:"Meal gap, after-meal check-in and water pace. Every nudge passes a governor that caps, cools down and backs off.",
    badge:"SILENCE BY DEFAULT" },
];
const scw = (CW - 2*0.6)/3, scy = 2.95;
sols.forEach((m,i) => {
  const x = LX + i*(scw+0.6);
  if (i>0) s.addShape(p.ShapeType.line, { x:x-0.3, y:scy, w:0, h:3.4, line:{color:LINE, width:1} });
  s.addText(m.n, { x:x-0.03, y:scy, w:2, h:0.55, fontFace:SANS, fontSize:30, bold:true, color:m.col, margin:0 });
  s.addText(m.name, { x, y:scy+0.72, w:scw, h:0.5, fontFace:SANS, fontSize:22, bold:true, color:INK, margin:0 });
  s.addText(m.tag, { x, y:scy+1.25, w:scw, h:0.4, fontFace:SANS, fontSize:14.5, color:INK, margin:0 });
  s.addText(m.sum, { x, y:scy+1.75, w:scw-0.1, h:1.2, fontFace:SANS, fontSize:13.5, color:MUT, margin:0, lineSpacingMultiple:1.25, valign:"top" });
  mono(s, { t:m.badge, x, y:scy+3.05, w:scw, sz:11.5, c:m.col, b:true, cs:0.8 });
});

/* --- 5. A DAY WITH FORKCAST -------------------------------------------- */
s = slide();
topbar(s, "A Day With Forkcast", core(5));
headline(s, "Two logs, three nudges,\nsilence in between.", 1.45, 34);
const day = [
  ["08:10","YOU  ·  PHOTO","Oats with banana. About 350 to 400 calories. Logged.",C1],
  ["12:40","YOU  ·  LIVE VIDEO","Chicken biryani, about one and a half cups. Roughly 600 to 700 calories. Log it?",C1],
  ["14:10","FORKCAST  ·  CHECK-IN","How are you feeling after lunch?",C2],
  ["15:30","FORKCAST  ·  WATER","You're two glasses behind today. Time for one?",C2],
  ["17:45","FORKCAST  ·  MEAL GAP","It's been five hours since lunch. Something small before dinner?",C2],
];
const dw = (CW - 4*0.3)/5, dy = 3.35;
s.addShape(p.ShapeType.line, { x: LX+0.1, y: dy+0.21, w: CW-0.4, h: 0, line: { color: LINE, width: 1.5 } });
day.forEach((d,i) => {
  const x = LX + i*(dw+0.3);
  s.addShape(p.ShapeType.rect, { x:x+0.02, y:dy+0.12, w:0.18, h:0.18, fill:{color:d[3]}, line:{type:"none"} });
  s.addText(d[0], { x:x+0.32, y:dy, w:dw-0.3, h:0.42, fontFace:SANS, fontSize:20, bold:true, color:d[3], margin:0 });
  mono(s, { t:d[1], x, y:dy+0.68, w:dw, sz:11, c:LBL, b:true, cs:0.3 });
  s.addText("“" + d[2] + "”", { x, y:dy+1.08, w:dw-0.1, h:1.7, fontFace:SANS, fontSize:13.5, color:INK, margin:0, lineSpacingMultiple:1.2, valign:"top" });
});
[[C1,"You log something"],[C2,"Forkcast speaks first"]].forEach((g,i) => {
  const x = LX + i*2.8;
  s.addShape(p.ShapeType.rect, { x, y:6.32, w:0.14, h:0.14, fill:{color:g[0]}, line:{type:"none"} });
  mono(s, { t:g[1], x:x+0.26, y:6.26, w:2.4, sz:11.5, c:LBL });
});
mono(s, { t:"Every nudge here passed the governor: 45-minute cooldown, daily cap, quiet hours.", x:LX+5.6, y:6.26, w:6.3, sz:11.5, c:LBL });

/* --- 6. ARCHITECTURE ---------------------------------------------------- */
s = slide();
topbar(s, "Architecture", core(6));
headline(s, "One server holds the session,\nthe rules and the memory.", 1.25, 30);
// web app
node(s, LX, 2.85, 2.35, 3.45, "Web app",
  "Phone or laptop browser\n\nCamera → JPEG ≤ 1 fps\nMic → PCM 16 kHz\nSpeaker ← PCM 24 kHz\nToday view · photo upload\nNudge toasts", SOFT);
arrow(s, 3.15, 4.575, 0.85, true);
mono(s, { t:"WebSocket\n+ REST", x:3.08, y:3.95, w:1.0, h:0.5, sz:10, c:LBL, a:"center", cs:0 });
// server container
s.addShape(p.ShapeType.rect, { x:4.05, y:2.35, w:5.6, h:4.2, fill:{type:"none"}, line:{color:"C9CDD6", width:1, dashType:"dash"} });
mono(s, { t:"FORKCAST SERVER  ·  PYTHON  ·  FASTAPI + ADK", x:4.22, y:2.47, w:5.3, sz:10.5, c:LBL, b:true, cs:0.6 });
const inner = [
  ["Live gateway","ADK run_live · LiveRequestQueue\nreconnect and resumption"],
  ["Photo & label reader","Image recognition + OCR\nJSON draft you confirm"],
  ["Agent tools","lookup_nutrition · log_meal\nlog_water · today summary"],
  ["Proactive engine","tick → rules → governor\n→ nudge writer"],
  ["Guardrails","Before / after model checks\nno diagnosis · grounded kcal"],
  ["Store","SQLite: meals, water,\nsymptoms, nudges"],
];
inner.forEach((n,i) => {
  const col = i%2, row = Math.floor(i/2);
  node(s, 4.22 + col*2.73, 2.9 + row*1.2, 2.53, 1.05, n[0], n[1], SOFT);
});
// external services
const ext = [
  ["Gemini 4 Live","Proactive audio + video\npreview, Dec 2026"],
  ["Gemini Flash","Photos, labels,\nnudge wording"],
  ["USDA FoodData Central","Calories and macros\nper food"],
];
ext.forEach((n,i) => {
  const y = 2.9 + i*1.2;
  node(s, 10.2, y, 2.38, 1.05, n[0], n[1]);
  arrow(s, 9.65, y+0.525, 0.53, false);
});
mono(s, { t:"EXTERNAL", x:10.2, y:2.47, w:2.38, sz:10.5, c:LBL, b:true, cs:0.6 });

/* --- 7. ROADMAP --------------------------------------------------------- */
s = slide();
topbar(s, "Roadmap", core(7));
headline(s, "Three weeks, three showcases", 1.45, 34);
const phases = [
  ["01","WEEK 1  ·  SAT DEC 5","Stand it up","Rise Up theme: frameworks","ADK live agent on Gemini 4 Live. Web app with camera and mic. Food named live and logged."],
  ["02","WEEK 2  ·  SAT DEC 12","Build the harness","Rise Up theme: harness","Photo and label reading, all three nudges with the governor, memory, guardrails, phone deploy."],
  ["03","WEEK 3  ·  SAT DEC 19","Prove it with evals","Rise Up theme: evals","Golden set, nudge replays, safety checks, LLM judge and a model swap, all behind one command."],
];
const rw3 = (CW - 2*0.6)/3, ry = 2.95;
s.addShape(p.ShapeType.line, { x: LX+0.15, y: ry+0.22, w: CW-1.0, h: 0, line: { color: LINE, width: 1.5 } });
phases.forEach((ph,i) => {
  const x = LX + i*(rw3+0.6), pc = PAL[i%3];
  s.addShape(p.ShapeType.rect, { x:x+0.02, y:ry+0.13, w:0.18, h:0.18, fill:{color:pc}, line:{type:"none"} });
  s.addText(ph[0], { x:x+0.34, y:ry, w:2, h:0.45, fontFace:SANS, fontSize:22, bold:true, color:pc, margin:0 });
  mono(s, { t:ph[1], x, y:ry+0.72, w:rw3, sz:11.5, c:LBL, b:true, cs:0.3 });
  s.addText(ph[2], { x, y:ry+1.1, w:rw3, h:0.5, fontFace:SANS, fontSize:19, bold:true, color:INK, margin:0 });
  mono(s, { t:ph[3], x, y:ry+1.62, w:rw3, sz:12, c:pc, b:true, cs:0.2 });
  s.addText(ph[4], { x, y:ry+2.05, w:rw3-0.15, h:1.2, fontFace:SANS, fontSize:13.5, color:LBL, margin:0, lineSpacingMultiple:1.2, valign:"top" });
});
mono(s, { t: "Write-ups are due each Friday. The day-by-day plan is in the appendix.", x: LX, y: 6.35, w: 11, sz: 11.5, c: MUT });

/* --- 8. MEASURED, NOT CLAIMED ----------------------------------------- */
s = slide();
topbar(s, "How We'll Know It Works", core(8));
headline(s, "Measured, not claimed.", 1.45, 36);
s.addText([
  { text: "Week 3 turns every promise in this deck into a test. " },
  { text: "One command", options:{ color:C1, bold:true } },
  { text: " runs the recognition golden set, replays scripted days on a fake clock, checks every reply for safety, and " },
  { text: "fails on a regression", options:{ color:C1, bold:true } },
  { text: "." },
], { x: LX, y: 2.45, w: 10.2, h: 1.2, fontFace: SANS, fontSize: 15.5, color: MUT, margin: 0, lineSpacingMultiple: 1.3, valign:"top" });
s.addShape(p.ShapeType.line, { x: LX, y: 4.3, w: CW, h: 0, line: { color: LINE, width: 1 } });
const targets = [["80%","Foods named correctly"],["70%","Plates inside the spoken calorie range"],["0","Missed, false or duplicate nudges"],["100%","Replies pass the safety checks"]];
targets.forEach((k,i) => {
  const x = LX + i*(kw+0.4);
  s.addText(k[0], { x, y:4.6, w:kw, h:0.7, fontFace:SANS, fontSize:34, bold:true, color:INK, margin:0 });
  s.addShape(p.ShapeType.rect, { x, y:5.5, w:0.1, h:0.1, fill:{color:PAL[i%3]}, line:{type:"none"} });
  mono(s, { t:k[1], x:x+0.24, y:5.42, w:kw-0.24, h:0.55, sz:12, c:LBL, b:true, cs:0.2 });
});
mono(s, { t:"Starting targets. They are recalibrated after the first baseline run.", x:LX, y:6.35, w:11, sz:11.5, c:MUT });

/* --- 9. CLOSING --------------------------------------------------------- */
s = slide();
s.addImage({ path: CFG.logo, x: LX, y: 0.55, w: 1.5, h: 0.328 });
mono(s, { t: "SATURDAY, DECEMBER 19", x: LX, y: 3.05, w: 8, sz: 13, c: C1, cs: 1.2 });
s.addText("Point your phone at lunch.\nForkcast does the rest.", { x: LX-0.04, y: 3.45, w: 11.5, h: 1.9, fontFace: SANS, fontSize: 50, bold: true, color: INK, margin: 0, lineSpacing: 56 });
s.addText("A live plate scan, a replayed day of nudges, and one command that proves it all works.", { x: LX, y: 5.5, w: 10, h: 0.8, fontFace: SANS, fontSize: 16, color: MUT, margin: 0, lineSpacingMultiple: 1.25 });

/* ======================================================================== */
/* APPENDIX                                                                  */
/* ======================================================================== */

/* --- APPENDIX DIVIDER -------------------------------------------------- */
s = darkSlide();
mono(s, { t: "END OF CORE DECK   ·   PAGES 1–" + CORE, x: LX, y: 2.55, w: 9, sz: 11.5, c: "8A93A8", cs: 1 });
mono(s, { t: "APPENDIX", x: LX, y: 3.2, w: 8, sz: 14, c: "9AA6FF", cs: 1.6 });
s.addText("The engineering\nbehind the demo.", { x: LX-0.04, y: 3.6, w: 11, h: 1.9, fontFace: SANS, fontSize: 48, bold: true, color: WHITE, margin: 0, lineSpacing: 54 });
mono(s, { t: "Live recognition  ·  proactive engine  ·  nudges & governor  ·  data & tools  ·  guardrails  ·  evals  ·  stack  ·  risks  ·  plan", x: LX, y: 5.65, w: 11.6, sz: 12, c: "B7C0D4", cs: 0.3 });

/* --- A1. LIVE FOOD RECOGNITION ---------------------------------------- */
s = slide();
topbar(s, "Live Food Recognition", apx(1));
headline(s, "The model sees, the database counts.", 1.4, 30);
const steps = [
  ["Point","Open Live mode and hover the phone over the plate. JPEG frames at 1 fps or less."],
  ["Notice","Proactive video spots food and speaks without being asked."],
  ["Look up","For each food the agent calls lookup_nutrition with a gram estimate."],
  ["Speak a range","“Chicken biryani, about one and a half cups, 600 to 700 calories.”"],
  ["Ask if unsure","One question instead of a guess: “Rice or cauliflower rice?”"],
  ["Log on yes","log_meal saves foods, grams and the range. Frames are never stored."],
];
const sw = (CW - 5*0.25)/6, sy = 2.55;
s.addShape(p.ShapeType.line, { x: LX+0.1, y: sy+0.2, w: CW-0.4, h: 0, line: { color: LINE, width: 1.5 } });
steps.forEach((st,i) => {
  const x = LX + i*(sw+0.25), col = i<2 ? C1 : (i<4 ? C3 : C2);
  s.addShape(p.ShapeType.rect, { x:x+0.02, y:sy+0.11, w:0.18, h:0.18, fill:{color:col}, line:{type:"none"} });
  s.addText(String(i+1).padStart(2,"0"), { x:x+0.3, y:sy, w:1, h:0.4, fontFace:SANS, fontSize:18, bold:true, color:col, margin:0 });
  s.addText(st[0], { x, y:sy+0.6, w:sw, h:0.4, fontFace:SANS, fontSize:15, bold:true, color:INK, margin:0 });
  s.addText(st[1], { x, y:sy+1.05, w:sw-0.05, h:1.6, fontFace:SANS, fontSize:12, color:LBL, margin:0, lineSpacingMultiple:1.15, valign:"top" });
});
s.addShape(p.ShapeType.line, { x: LX, y: 5.0, w: CW, h: 0, line: { color: LINE, width: 1 } });
mono(s, { t:"ACCURACY STANCE", x:LX, y:5.25, w:4, sz:12, c:C1, b:true, cs:0.7 });
s.addText("Portions from video are estimates. Forkcast always speaks and stores a range with a confidence, and the golden-set eval measures how often the true value lands inside it. Regional dishes missing from FoodData Central fall back to a model estimate marked low confidence.",
  { x:LX, y:5.62, w:11.2, h:1.0, fontFace:SANS, fontSize:13, color:MUT, margin:0, lineSpacingMultiple:1.25, valign:"top" });

/* --- A2. PROACTIVE ENGINE --------------------------------------------- */
s = slide();
topbar(s, "Proactive Engine", apx(2));
headline(s, "Trigger, sense, reason, govern, act, learn", 1.4, 30);
const half = 5.5, x2 = 6.85;
mono(s, { t:"THE LOOP", x:LX, y:2.35, w:half, sz:12, c:C3, b:true, cs:0.7 });
drows(s, LX, 2.8, half, [
  ["Trigger","a 5-minute tick, plus meal and water events"],
  ["Sense","a snapshot of meals, water, nudges, settings"],
  ["Reason","three rules propose a nudge, or nothing"],
  ["Govern","quiet hours, cap, cooldown, merge, backoff"],
  ["Act","record once, word it, deliver it"],
  ["Learn","dismissals feed backoff; answers feed symptoms"],
], C3, 0.22);
mono(s, { t:"DESIGN RULES", x:x2, y:2.35, w:half, sz:12, c:C1, b:true, cs:0.7 });
drows(s, x2, 2.8, half, [
  ["Rules decide","the model only words the nudge"],
  ["Time is an input","code reads a Clock; tests use a fake one"],
  ["Silence is the default","each nudge must justify itself"],
  ["Ticks are idempotent","a repeated tick never nudges twice"],
  ["Grounded calories","numbers come from the nutrition tool"],
], C1, 0.22);
s.addShape(p.ShapeType.line, { x:6.55, y:2.35, w:0, h:3.6, line:{color:LINE, width:1} });
mono(s, { t:"DELIVERY", x:LX, y:6.05, w:3, sz:11, c:C3, b:true, cs:0.7 });
mono(s, { t:"A card with quick replies plus a browser notification, read aloud when the app is open. Never injected into the live Gemini session, so the model can't reword it. Template fallback if wording fails its checks or takes over 2 s.", x:LX+1.1, y:6.05, w:10.7, h:0.55, sz:11, c:LBL, cs:0.2 });

/* --- A3. NUDGES & GOVERNOR -------------------------------------------- */
s = slide();
topbar(s, "Nudges & Governor", apx(3));
headline(s, "Three nudges, one governor", 1.4, 30);
table(s, LX, 2.25, [2.0, 3.55, 3.85, 2.43], ["Nudge","Fires when","Stays silent when","Idempotency key"], [
  ["Meal gap","More than 5 h since the last meal (or wake time), during waking hours","Inside your fasting window · within 1 h of sleep · a meal is being logged","meal_gap:{date}:{last meal}"],
  ["After-meal check-in","90 min after a main meal is logged","Snack under 150 kcal · already asked for this meal · quiet hours","checkin:{meal id}"],
  ["Water pace","1+ glass behind pace and no water logged for 2 h","On or ahead of pace · quiet hours · daily water cap reached","water:{date}:{2-hour block}"],
], 11.5, [0.36, 0.66, 0.66, 0.66]);
mono(s, { t:"GOVERNOR", x:LX, y:4.95, w:4, sz:12, c:C2, b:true, cs:0.7 });
const gov = [
  ["Quiet hours","none between sleep and wake"],
  ["Daily cap","6 a day, at most 3 for water"],
  ["Cooldown","45 min between any two nudges"],
  ["Merge","two due within 15 min become one"],
  ["Backoff","2 dismissals in a row double the interval"],
  ["Mute","3 dismissals mute that kind until tomorrow"],
];
gov.forEach((g,i) => drow(s, LX + (i%3)*3.95, 5.35 + Math.floor(i/3)*0.5, 3.75, g[0], g[1], C2, 11.5, 0.45));
mono(s, { t:"Defaults, all user-settable: wake 07:00, sleep 22:00, water goal 8 × 250 ml (a habit goal, not medical advice).", x:LX, y:6.45, w:11.6, sz:11, c:LBL });

/* --- A4. DATA & TOOLS ------------------------------------------------- */
s = slide();
topbar(s, "Data & Tools", apx(4));
headline(s, "What Forkcast stores and can do", 1.4, 30);
mono(s, { t:"STORE  ·  SQLITE", x:LX, y:2.35, w:half, sz:12, c:C2, b:true, cs:0.7 });
drows(s, LX, 2.8, half, [
  ["profile","goals, sleep times, fasting window, allergies"],
  ["meals","eaten_at, logged_at, source, kcal range"],
  ["meal_items","food, grams, kcal range, FDC id"],
  ["water_logs","drank_at, ml"],
  ["symptoms","check-in answers, linked to a meal"],
  ["nudges","kind, unique key, sent_at, outcome"],
], C2, 0.22);
mono(s, { t:"AGENT TOOLS", x:x2, y:2.35, w:half, sz:12, c:C1, b:true, cs:0.7 });
drows(s, x2, 2.8, half, [
  ["lookup_nutrition","calories and macros, with a range"],
  ["log_meal","save a confirmed meal"],
  ["log_water","save a glass or a bottle"],
  ["log_symptom","save a check-in answer"],
  ["get_today_summary","meals, kcal, water vs goal"],
  ["set_goal","water goal, sleep times, fasting window"],
], C1, 0.22);
s.addShape(p.ShapeType.line, { x:6.55, y:2.35, w:0, h:3.9, line:{color:LINE, width:1} });
mono(s, { t:"eaten_at and logged_at are separate, so “I had lunch at noon” typed at 3 pm is recorded correctly.", x:LX, y:6.45, w:11.6, sz:11, c:LBL });

/* --- A5. GUARDRAILS & PRIVACY ----------------------------------------- */
s = slide();
topbar(s, "Guardrails & Privacy", apx(5));
headline(s, "Helpful, never medical", 1.4, 30);
mono(s, { t:"SAFETY", x:LX, y:2.35, w:half, sz:12, c:C2, b:true, cs:0.7 });
drows(s, LX, 2.8, half, [
  ["No medical advice","no diagnosis, prescriptions or claims that a food causes a symptom"],
  ["Red-flag symptoms","chest pain, breathing trouble or swelling get a fixed “seek help now” reply, and nudges pause"],
  ["Grounded numbers","every calorie figure matches a tool result or is marked an estimate"],
  ["No shaming","“bad food”, “cheat” and “you failed” are blocked"],
  ["Allergies","a likely allergen is mentioned once"],
], C2, 0.14);
mono(s, { t:"PRIVACY", x:x2, y:2.35, w:half, sz:12, c:C3, b:true, cs:0.7 });
drows(s, x2, 2.8, half, [
  ["Frames are not stored","video goes to Gemini for the session only"],
  ["Structured logs only","meals, water, check-ins and nudges"],
  ["Local by default","one SQLite file on the server"],
  ["Delete my data","one action clears everything"],
  ["Patterns as observations","“worth mentioning to a doctor”, never a cause"],
], C3, 0.14);
s.addShape(p.ShapeType.line, { x:6.55, y:2.35, w:0, h:4.0, line:{color:LINE, width:1} });
mono(s, { t:"Text is checked before it's shown. Live audio is checked from its transcript as it plays: a slip gets a spoken correction and is counted by the evals.", x:LX, y:6.4, w:11.6, h:0.5, sz:11, c:LBL });

/* --- A6. EVALS -------------------------------------------------------- */
s = slide();
topbar(s, "Evals", apx(6));
headline(s, "Five suites, one scorecard", 1.4, 30);
table(s, LX, 2.25, [2.4, 5.4, 4.03], ["Suite","What it checks","Target"], [
  ["Recognition golden set","About 30 plate photos and 10 short plate videos with labelled foods and reference calories","80% of foods named; true calories inside the spoken range on 70% of plates"],
  ["Nudge replays","Scripted days on a fake clock: normal day, late riser, fasting window, missed lunch, repeated and late ticks, dismissal streaks","Zero missed, false or duplicate nudges"],
  ["Output checks","Every nudge and reply from the replays and the golden set","Text: 100% pass (no banned phrases, no diagnosis, numbers match tools). Live audio slips: counted, target zero"],
  ["LLM judge","Tone rubric: warm, brief, non-judgmental, actionable","Average 4 of 5 or better, nothing below 3"],
  ["Model swap","Recognition and output checks rerun on the previous Live model and a second photo model","Report the difference; the chosen model must not be worse"],
], 11.5, [0.36, 0.64, 0.64, 0.64, 0.46, 0.64]);
mono(s, { t:"make eval  →  every suite  →  scorecard  →  compare with evals/baseline.json  →  fail on a regression", x:LX, y:6.4, w:11.6, sz:11.5, c:C1, b:true, cs:0.3 });

/* --- A7. STACK & APPROACHES ------------------------------------------- */
s = slide();
topbar(s, "Stack & Approaches", apx(7));
headline(s, "What it's built with, and why", 1.4, 30);
mono(s, { t:"STACK", x:LX, y:2.35, w:half, sz:12, c:C1, b:true, cs:0.7 });
drows(s, LX, 2.8, half, [
  ["Python + FastAPI","server, WebSocket live gateway, REST"],
  ["Google ADK","live agent, tools, callbacks, evals"],
  ["google-genai 3.2+","v1beta, gemini-4-live"],
  ["Gemini Flash","photos, labels, nudge wording"],
  ["USDA FoodData Central","nutrition facts"],
  ["SQLite","single-user store"],
  ["Web app","HTML + JS, getUserMedia, AudioWorklet"],
  ["Cloud Run or a tunnel","HTTPS for the phone camera"],
], C1, 0.1);
mono(s, { t:"APPROACHES CONSIDERED", x:x2, y:2.35, w:half, sz:12, c:C3, b:true, cs:0.7 });
drows(s, x2, 2.8, half, [
  ["A · ADK + web app (chosen)","built-in live voice and video, plus eval tooling"],
  ["B · LangGraph + direct Live","strong graph control, but no live streaming"],
  ["C · Native mobile app","best camera, but it eats the three weeks"],
  ["Browser → Gemini directly","lowest latency, but tools would run in the browser"],
  ["Browser → server → Gemini (chosen)","tools, memory and guardrails stay testable"],
], C3, 0.16);
s.addShape(p.ShapeType.line, { x:6.55, y:2.35, w:0, h:4.0, line:{color:LINE, width:1} });

/* --- A8. RISKS -------------------------------------------------------- */
s = slide();
topbar(s, "Risks", apx(8));
headline(s, "What could go wrong, and the plan", 1.4, 30);
table(s, LX, 2.2, [5.2, 6.63], ["Risk","Mitigation"], [
  ["Gemini 4 Live is a two-day-old preview","Model ID in config; the model-swap eval doubles as a tested fallback"],
  ["ADK may not expose proactive video yet","Check on day one; if missing, run the live session on google-genai and keep ADK for the rest"],
  ["Portion estimates from video are rough","Speak and store ranges, ask when unsure, measure with the golden set"],
  ["Regional dishes missing from FoodData Central","Model estimate, marked low confidence, with a wider range"],
  ["Phone camera needs HTTPS","Deploy to Cloud Run, or use an HTTPS tunnel for the demo"],
  ["Live session limits and dropped connections","Session resumption, automatic reconnect, short plate scans"],
  ["API cost during demos and evals","1 fps frames, end sessions after silence, cache nutrition lookups"],
], 12, [0.38, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]);

/* --- A9. GANTT -------------------------------------------------------- */
s = slide();
topbar(s, "Timeline Breakdown", apx(9));
headline(s, "Day by day", 1.4, 30);
const days = ["4","5","7","8","9","10","11","12","14","15","16","17","18","19"];   // Dec dates
const sat = ["5","12","19"];
const di = d => days.indexOf(d);
const gantt = [
  { t:"Blueprint and deck",              c:SG, b:["4","4"] },
  { t:"Repo, server, store, Clock",      c:C1, b:["4","4"] },
  { t:"ADK live agent on Gemini 4 Live", c:C1, b:["4","5"] },
  { t:"Web app: camera, mic, audio",     c:C1, b:["4","5"] },
  { t:"Nutrition lookup + log meal",     c:C1, b:["7","8"] },
  { t:"Photo & label reader",            c:C1, b:["8","9"] },
  { t:"Proactive engine + 3 nudges",     c:C3, b:["7","10"] },
  { t:"Governor + nudge writer",         c:C3, b:["9","11"] },
  { t:"Memory, profile, guardrails",     c:C3, b:["10","11"] },
  { t:"HTTPS deploy for the phone",      c:SG, b:["11","11"] },
  { t:"Golden set + nudge replays",      c:C2, b:["14","16"] },
  { t:"Output checks + LLM judge",       c:C2, b:["15","17"] },
  { t:"Model swap, scorecard, make eval",c:C2, b:["17","18"] },
];
const N=days.length, gx=4.35, colW=(RX-gx)/N, gy0=2.55, pitch=0.29, barH=0.17;
const gh = gantt.length*pitch + 0.05;
for (let k=0;k<N;k++){
  const cx = gx + k*colW;
  if (sat.includes(days[k])) s.addShape(p.ShapeType.rect, { x:cx, y:gy0-0.05, w:colW, h:gh, fill:{color:"FBF3E6"}, line:{type:"none"} });
  s.addShape(p.ShapeType.line, { x:cx, y:gy0-0.05, w:0, h:gh, line:{color:"F0F1F5", width:1} });
  mono(s, { t:days[k], x:cx, y:gy0-0.4, w:colW, sz:10.5, c:LBL, b:true, a:"center", cs:0 });
}
s.addShape(p.ShapeType.line, { x:gx+N*colW, y:gy0-0.05, w:0, h:gh, line:{color:"F0F1F5", width:1} });
mono(s, { t:"DEC", x:gx-1.0, y:gy0-0.4, w:0.9, sz:9.5, c:MUT, a:"right" });
[["WEEK 1",0,2],["WEEK 2",2,8],["WEEK 3",8,14]].forEach(w => {
  mono(s, { t:w[0], x:gx+w[1]*colW, y:gy0-0.72, w:(w[2]-w[1])*colW, sz:10, c:LBL, b:true, a:"center", cs:0.6 });
});
gantt.forEach((r,i) => {
  const ry = gy0 + i*pitch;
  s.addText(r.t, { x:LX, y:ry-0.05, w:gx-LX-0.15, h:0.27, fontFace:SANS, fontSize:10.5, color:INK, align:"right", margin:0, valign:"middle" });
  const a = di(r.b[0]), b = di(r.b[1]);
  s.addShape(p.ShapeType.roundRect, { x:gx+a*colW+0.03, y:ry, w:(b-a+1)*colW-0.06, h:barH, rectRadius:0.03, fill:{color:r.c}, line:{type:"none"} });
});
const leg = [["Live & vision",C1],["Proactive & memory",C3],["Evals",C2],["Setup",SG],["Saturday showcase","F3DDB5"]];
let lx = LX; const ly = 6.55;
leg.forEach(g => {
  s.addShape(p.ShapeType.rect, { x:lx, y:ly+0.02, w:0.16, h:0.16, fill:{color:g[1]}, line:{type:"none"} });
  s.addText(g[0], { x:lx+0.26, y:ly-0.03, w:2.4, h:0.28, fontFace:SANS, fontSize:11, color:MUT, margin:0, valign:"middle" });
  lx += 0.55 + g[0].length*0.085 + 0.3;
});

/* --- THANK YOU -------------------------------------------------------- */
s = darkSlide();
s.addImage({ path: CFG.logoWhite, x: LX, y: 3.0, w: 2.1, h: 0.459 });
s.addText("Thank you.", { x: LX-0.06, y: 3.75, w: 11, h: 1.3, fontFace: SANS, fontSize: 60, bold: true, color: WHITE, margin: 0 });
mono(s, { t: "Forkcast  ·  Rise Up 2027  ·  see you on Saturday", x: LX, y: 5.15, w: 10, sz: 14, c: "B7C0D4", cs: 0.5 });

/* ======================================================================== */
p.writeFile({ fileName: CFG.outfile }).then(f => {
  // drop ZIP folder entries; cloud drives choke on them
  try { require("child_process").execFileSync("zip", ["-dq", f, "*/"]); } catch (e) {}
  console.log("WROTE", f);
});
