package report

// htmlTemplate is the self-contained review page: inline CSS and JS only, no external fonts,
// scripts or images, so it works offline and as an e-mail attachment. Everything dynamic goes
// through html/template's contextual escaping (AI text and Terraform included). Without
// JavaScript the page stays complete: the table of contents, collapsible blocks and the
// narrow-screen menu are plain HTML/CSS; the script only adds scroll-spy, copy buttons and
// print expansion. Light theme only.
const htmlTemplate = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light only">
<title>{{.ReviewLabel}} · {{.App}} · {{.RunID}}</title>
<style>
:root {
  color-scheme: light;
  --navy:#0f172a; --fg:#1e293b; --muted:#64748b; --faint:#94a3b8; --line:#e5e7eb; --line-soft:#f1f5f9;
  --bg:#ffffff; --tint:#f8fafc; --blue:#2563eb; --blue-dark:#1d4ed8; --blue-light:#3b82f6; --blue-soft:#eff6ff;
  --good:#047857; --good-soft:#ecfdf5; --warn:#b45309; --warn-soft:#fffbeb; --bad:#b91c1c; --bad-soft:#fef2f2;
  --info:#1d4ed8; --info-soft:#eff6ff; --neutral:#475569; --neutral-soft:#f1f5f9;
  --shadow:0 1px 2px rgba(15,23,42,.04), 0 4px 16px rgba(15,23,42,.04);
  --mono:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
  --sans:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Inter","Helvetica Neue",Arial,sans-serif;
  --top:56px;
}
* { box-sizing:border-box; }
html { scroll-behavior:smooth; background:#fff; }
body { margin:0; font:15px/1.7 var(--sans); color:var(--fg); background:#fff; -webkit-text-size-adjust:100%; -webkit-font-smoothing:antialiased; }
a { color:var(--blue); text-decoration:none; } a:hover { text-decoration:underline; }
code, pre, .mono { font-family:var(--mono); font-size:13px; }
h1, h2, h3 { color:var(--navy); line-height:1.25; }

/* top accent line and bar */
.topline { height:3px; background:linear-gradient(90deg,var(--blue-dark),var(--blue-light) 55%,#93c5fd); }
.topbar { position:sticky; top:0; z-index:20; height:var(--top); display:flex; align-items:center; gap:14px; padding:0 32px;
  background:rgba(255,255,255,.92); backdrop-filter:saturate(180%) blur(8px); -webkit-backdrop-filter:saturate(180%) blur(8px); border-bottom:1px solid var(--line); }
.logo { display:flex; align-items:center; gap:10px; font-weight:700; color:var(--navy); font-size:15px; letter-spacing:-.01em; }
.logo i { width:22px; height:22px; border-radius:6px; background:linear-gradient(135deg,var(--blue-dark),var(--blue-light)); box-shadow:inset 0 0 0 5px rgba(255,255,255,.0); position:relative; }
.logo i::after { content:""; position:absolute; inset:7px; border-radius:2px; background:#fff; }
.crumb { color:var(--muted); font-size:14px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.crumb::before { content:"/"; color:var(--line); margin-right:14px; }
.topbar .spacer { flex:1; }
.topbar .runid { color:var(--muted); font-size:13px; white-space:nowrap; }

/* hero */
.hero { position:relative; padding:88px 32px 72px; text-align:center; overflow:hidden;
  background:radial-gradient(60% 70% at 50% 0%, rgba(59,130,246,.16) 0%, rgba(59,130,246,.06) 45%, rgba(255,255,255,0) 75%), linear-gradient(180deg,#f5f9ff 0%,#ffffff 100%);
  border-bottom:1px solid var(--line-soft); }
.hero-inner { max-width:880px; margin:0 auto; }
.eyebrow { display:inline-flex; align-items:center; gap:10px; flex-wrap:wrap; justify-content:center; margin:0 0 28px; }
.label-pill { display:inline-block; padding:6px 14px; border-radius:999px; border:1px solid #bfdbfe; background:rgba(255,255,255,.8);
  color:var(--blue-dark); font-size:11.5px; font-weight:600; letter-spacing:.14em; text-transform:uppercase; }
.status { display:inline-flex; align-items:center; gap:7px; padding:5px 12px; border-radius:999px; font-size:12.5px; font-weight:500;
  background:#fff; border:1px solid var(--line); color:var(--fg); }
.status::before { content:""; width:7px; height:7px; border-radius:50%; background:var(--neutral); }
.status.good::before { background:#10b981; } .status.warn::before { background:#f59e0b; }
.status.bad::before { background:#ef4444; } .status.info::before { background:var(--blue-light); }
.hero h1 { margin:0; font-size:clamp(38px,5.4vw,64px); line-height:1.08; font-weight:750; letter-spacing:-.035em; color:var(--navy); overflow-wrap:anywhere; }
.hero h1 em { font-style:normal; color:var(--blue); background:linear-gradient(90deg,var(--blue-dark),var(--blue-light)); -webkit-background-clip:text; background-clip:text; -webkit-text-fill-color:transparent; }
.subtitle { margin:24px auto 0; max-width:720px; color:var(--muted); font-size:18px; line-height:1.65; }
.actions { display:flex; flex-wrap:wrap; justify-content:center; gap:12px; margin-top:36px; }
.btn { display:inline-flex; align-items:center; gap:8px; height:44px; padding:0 22px; border-radius:10px; font-weight:600; font-size:15px;
  border:1px solid var(--line); background:#fff; color:var(--navy); box-shadow:0 1px 2px rgba(15,23,42,.05); transition:border-color .15s, box-shadow .15s, transform .15s; }
.btn:hover { text-decoration:none; border-color:#cbd5e1; box-shadow:0 4px 12px rgba(15,23,42,.08); transform:translateY(-1px); }
.btn.primary { background:var(--blue); border-color:var(--blue); color:#fff; box-shadow:0 1px 2px rgba(37,99,235,.2), 0 6px 16px rgba(37,99,235,.22); }
.btn.primary:hover { background:var(--blue-dark); border-color:var(--blue-dark); }
.facts { margin:40px auto 0; display:flex; flex-wrap:wrap; justify-content:center; gap:6px 28px; color:var(--muted); font-size:13.5px; }
.facts b { color:var(--fg); font-weight:600; }

/* layout below the hero: sidebar + content */
.layout { display:grid; grid-template-columns:248px minmax(0,1fr); max-width:1320px; margin:0 auto; padding:0 32px; gap:56px; }
#toc { position:sticky; top:var(--top); align-self:start; max-height:calc(100vh - var(--top)); overflow-y:auto; padding:40px 0 40px; font-size:14px; }
.toc-title { margin:0 0 12px 14px; font-size:11.5px; font-weight:600; letter-spacing:.12em; text-transform:uppercase; color:var(--faint); }
#toc ul { list-style:none; margin:0; padding:0; }
#toc .toc-list > li { padding:6px 0; border-top:1px solid var(--line-soft); }
#toc .toc-list > li:first-child { border-top:0; }
#toc li ul { margin:2px 0 4px; }
#toc a { display:flex; justify-content:space-between; gap:8px; padding:5px 12px; border-left:2px solid transparent; color:var(--fg); text-decoration:none; overflow-wrap:anywhere; font-weight:500; }
#toc li ul a { color:var(--muted); font-size:13.5px; padding:3px 12px 3px 24px; font-weight:400; }
#toc .t { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
#toc a:hover { color:var(--blue); }
#toc a.active { color:var(--blue); border-left-color:var(--blue); }
#toc .count { color:var(--faint); font-variant-numeric:tabular-nums; font-weight:400; font-size:12.5px; white-space:nowrap; }
#toc .count.bad { color:var(--bad); font-weight:600; }
.toc-toggle, .toc-label { display:none; }
main { padding:40px 0 80px; min-width:0; max-width:980px; }

/* cards */
section.block { background:#fff; border:1px solid var(--line); border-radius:14px; padding:32px 36px; margin:0 0 28px; box-shadow:var(--shadow); scroll-margin-top:calc(var(--top) + 20px); }
section.block > h2 { margin:0 0 6px; font-size:22px; font-weight:700; letter-spacing:-.015em; display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
.lead { color:var(--muted); margin:0 0 22px; font-size:15px; max-width:72ch; }
h3 { font-size:15.5px; font-weight:650; margin:30px 0 12px; display:flex; align-items:center; gap:8px; flex-wrap:wrap; scroll-margin-top:calc(var(--top) + 20px); }
h3 .n { color:var(--faint); font-weight:400; font-size:14px; }
.empty { color:var(--muted); margin:6px 0; }
.prose { max-width:72ch; } .prose p { margin:0 0 12px; }
ul.list { margin:4px 0 12px; padding-left:20px; } ul.list li { margin:4px 0; }
ul.list li::marker { color:var(--faint); }

/* quiet metric cards */
.metrics { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr)); gap:14px; margin:6px 0 26px; }
.metric { border:1px solid var(--line); border-radius:12px; padding:18px 20px; background:#fff; min-width:0; }
.metric .label { text-transform:uppercase; letter-spacing:.1em; font-size:11px; font-weight:600; color:var(--faint); margin-bottom:10px; }
.metric .value { font-size:22px; font-weight:650; line-height:1.2; color:var(--navy); letter-spacing:-.01em; overflow-wrap:anywhere; font-variant-numeric:tabular-nums; }
.metric .value.alert { color:var(--bad); }
.metric .value.muted { color:var(--faint); font-weight:500; }
.metric .sub { color:var(--muted); font-size:13px; margin-top:8px; display:flex; flex-wrap:wrap; gap:6px; align-items:center; overflow-wrap:anywhere; }
.metric.accent .value { color:var(--blue-dark); }

.callout { margin:0 0 24px; padding:14px 18px; border-radius:10px; border:1px solid #dbeafe; background:var(--blue-soft); color:var(--navy); font-size:14.5px; }
.callout b { font-weight:600; }
.callout.bad { border-color:#fecaca; background:var(--bad-soft); }
.callout.bad b { color:var(--bad); }

/* tables */
.table-wrap { overflow-x:auto; border:1px solid var(--line); border-radius:10px; margin:8px 0 16px; }
table { border-collapse:collapse; width:100%; font-size:14px; }
th, td { text-align:left; padding:11px 14px; vertical-align:top; border-bottom:1px solid var(--line-soft); }
tr:last-child > td { border-bottom:0; }
th { background:var(--tint); font-weight:600; font-size:11.5px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); white-space:nowrap; border-bottom:1px solid var(--line); }
td.mono, td .mono { font-size:12.5px; overflow-wrap:anywhere; }
td.id { white-space:nowrap; font-family:var(--mono); font-size:12.5px; }
table.kv td:first-child { width:220px; color:var(--muted); }
table.kv td.mono { color:var(--fg); }
th.num, td.num { text-align:right; font-variant-numeric:tabular-nums; }
.c-zero { color:#cbd5e1; } .c-muted { color:var(--muted); } .c-bad { color:var(--bad); }

/* small tags */
.tag { display:inline-flex; align-items:center; gap:4px; padding:1px 9px; border-radius:6px; font-size:12px; font-weight:600; line-height:20px; white-space:nowrap;
  background:var(--neutral-soft); color:var(--neutral); }
.tag::first-letter { text-transform:uppercase; }
.tag.create, .tag.good { background:var(--good-soft); color:var(--good); }
.tag.update, .tag.info { background:var(--blue-soft); color:var(--blue-dark); }
.tag.replace, .tag.warn { background:var(--warn-soft); color:var(--warn); }
.tag.delete, .tag.bad { background:var(--bad-soft); color:var(--bad); }
.tag.action { min-width:70px; justify-content:center; text-transform:lowercase; }
.sev { font-weight:600; text-transform:capitalize; }
.sev-critical, .sev-high { color:var(--bad); } .sev-medium { color:var(--warn); } .sev-low, .sev-info { color:var(--muted); }
.risk-low { color:var(--good); } .risk-medium { color:var(--warn); } .risk-high, .risk-critical { color:var(--bad); }

/* collapsible blocks */
details { border:1px solid var(--line); border-radius:10px; margin:8px 0; background:#fff; scroll-margin-top:calc(var(--top) + 20px); }
details > summary { cursor:pointer; padding:11px 16px; list-style:none; display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
details > summary:hover { background:var(--tint); border-radius:10px; }
details > summary::-webkit-details-marker { display:none; }
details > summary::before { content:""; width:6px; height:6px; border-right:1.5px solid var(--faint); border-bottom:1.5px solid var(--faint); transform:rotate(-45deg); transition:transform .15s; margin-right:2px; }
details[open] > summary::before { transform:rotate(45deg); }
details[open] > summary { border-bottom:1px solid var(--line); border-radius:10px 10px 0 0; }
details > summary .addr { font-family:var(--mono); font-size:13px; color:var(--navy); overflow-wrap:anywhere; }
details > summary .meta { color:var(--faint); font-size:12.5px; }
details > summary .grow { flex:1; min-width:0; }
details .body { padding:12px 16px; }
.attr td { font-family:var(--mono); font-size:12.5px; overflow-wrap:anywhere; }
.attr td:first-child { width:28%; color:var(--muted); }
.attr .before { color:var(--faint); }
.attr .masked { color:var(--warn); font-style:italic; }
.attr pre { margin:0; white-space:pre-wrap; }

/* code */
.copy { font:500 12px var(--sans); color:var(--muted); background:#fff; border:1px solid var(--line); border-radius:6px; padding:3px 10px; cursor:pointer; }
.copy:hover { border-color:var(--blue-light); color:var(--blue); }
.copy.done { color:var(--good); border-color:#a7f3d0; }
.code { overflow:auto; background:var(--tint); border-radius:0 0 10px 10px; max-height:70vh; }
.code table { font-family:var(--mono); font-size:12.5px; line-height:1.65; width:auto; min-width:100%; }
.code td { border:0; padding:0 16px 0 12px; white-space:pre; vertical-align:top; color:var(--fg); }
.code td.ln { color:#cbd5e1; text-align:right; user-select:none; -webkit-user-select:none; width:1%; padding-left:16px; border-right:1px solid var(--line); }
.code tr:first-child td { padding-top:12px; } .code tr:last-child td { padding-bottom:12px; }
pre.plain { margin:0; padding:14px 16px; white-space:pre; overflow:auto; max-height:70vh; background:var(--tint); border-radius:0 0 10px 10px; font-size:12.5px; line-height:1.65; }
.cmd { display:inline-block; font-family:var(--mono); font-size:12.5px; background:var(--tint); border:1px solid var(--line); border-radius:6px; padding:1px 8px; color:var(--navy); }

footer { color:var(--faint); font-size:13px; text-align:center; padding:28px 32px 40px; border-top:1px solid var(--line-soft); }

/* narrow screens: the sidebar becomes an "On this page" menu (checkbox toggle: works without JavaScript) */
@media (max-width: 960px) {
  .topbar { padding:0 18px; } .topbar .runid { display:none; }
  .hero { padding:56px 20px 48px; }
  .subtitle { font-size:16.5px; }
  .actions .btn { flex:1 1 0; justify-content:center; padding:0 14px; white-space:nowrap; }
  .actions .btn.primary { flex-basis:100%; }
  .facts { margin-top:28px; gap:4px 18px; }
  .layout { display:block; padding:0; }
  #toc { position:sticky; top:var(--top); z-index:10; max-height:calc(100vh - var(--top)); padding:0 20px; background:rgba(255,255,255,.96); border-bottom:1px solid var(--line); }
  .toc-title { display:none; }
  .toc-label { display:flex; align-items:center; justify-content:space-between; cursor:pointer; font-weight:600; font-size:14px; color:var(--navy); height:46px; }
  .toc-label::after { content:""; width:7px; height:7px; border-right:1.5px solid var(--muted); border-bottom:1.5px solid var(--muted); transform:rotate(45deg); margin-right:4px; }
  #toc .toc-list { display:none; padding:0 0 12px; }
  .toc-toggle:checked ~ .toc-list { display:block; }
  .toc-toggle:checked ~ .toc-label::after { transform:rotate(-135deg); }
  main { padding:24px 14px 48px; }
  section.block { padding:22px 18px; border-radius:12px; scroll-margin-top:calc(var(--top) + 60px); }
  h3, details { scroll-margin-top:calc(var(--top) + 60px); }
  table.kv td:first-child { width:38%; }
  .metrics { grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; }
  .metric { padding:14px 14px; }
  .metric .value { font-size:19px; }
  .table-wrap > table:not(.kv):not(.attr) { min-width:560px; }
  .hero h1 { font-size:36px; }
}

/* print: no bars or sidebar, flat cards, every block expanded (the script opens <details> before printing) */
@media print {
  body { font-size:12px; }
  .topline, .topbar, #toc, .copy, .actions { display:none; }
  .hero { background:none; padding:12px 0 18px; text-align:left; border:0; }
  .hero-inner { max-width:none; } .eyebrow { justify-content:flex-start; margin-bottom:10px; }
  .hero h1 { font-size:30px; } .hero h1 em { -webkit-text-fill-color:currentColor; color:var(--blue-dark); background:none; }
  .subtitle { margin:10px 0 0; max-width:none; font-size:13px; } .facts { justify-content:flex-start; margin-top:10px; }
  .layout { display:block; padding:0; max-width:none; }
  main { padding:0; max-width:none; }
  section.block, .metric { box-shadow:none; border-color:#ccc; }
  section.block { break-inside:auto; padding:16px 0; border:0; border-top:1px solid #ccc; border-radius:0; }
  .metric, details { break-inside:avoid-page; }
  .code, pre.plain { max-height:none; overflow:visible; }
  .code td, pre.plain { white-space:pre-wrap; }
  a { color:inherit; }
}
</style>
</head>
<body>
<div class="topline"></div>
<div class="topbar">
  <span class="logo"><i></i>infra-pilot</span>
  <span class="crumb">{{.ReviewLabel}} · {{.App}}</span>
  <span class="spacer"></span>
  <span class="runid">Run {{.RunID}}</span>
</div>

<header class="hero">
  <div class="hero-inner">
    <div class="eyebrow">
      <span class="label-pill">{{.ReviewLabel}}</span>
      <span class="status {{.State.Class}}" role="status">{{.State.Label}}</span>
    </div>
    <h1>{{.App}} is <em>{{.State.Phrase}}</em></h1>
    <p class="subtitle">{{.Subtitle}}</p>
    <div class="actions">
      <a class="btn primary" href="#plan">Review plan &rarr;</a>
      <a class="btn" href="#code">Terraform code</a>
      <a class="btn" href="#review">AI review</a>
    </div>
    <div class="facts">
      {{if .Environment}}<span>Environment <b>{{.Environment}}</b></span>{{end}}
      {{if .Cloud}}<span>Cloud <b>{{.Cloud}}</b></span>{{end}}
      {{if .TargetName}}<span>Runtime <b>{{.TargetName}}</b></span>{{end}}
      <span>Started <b>{{.Started.Format "2 Jan 2006, 15:04 MST"}}</b></span>
      {{if .Approval}}{{if .Approval.Approver}}<span>Approved by <b>{{.Approval.Approver}}</b> · {{.Approval.ApprovedAt.Format "2006-01-02 15:04 MST"}}</span>{{end}}{{end}}
    </div>
  </div>
</header>

<div class="layout">

<nav id="toc" aria-label="Contents">
  <p class="toc-title">On this page</p>
  <input type="checkbox" id="toc-toggle" class="toc-toggle">
  <label for="toc-toggle" class="toc-label">On this page</label>
  <ul class="toc-list">
    <li><a href="#summary">Overview</a>
      {{if .Summary}}{{if .Summary.Risky}}<ul><li><a href="#destructive">Destructive changes <span class="count bad">{{len .Summary.Risky}}</span></a></li></ul>{{end}}{{end}}
    </li>
    <li><a href="#readiness">Before you approve <span class="count{{if eq .Verdict.Class "bad"}} bad{{end}}">{{.Verdict.Decision}}</span></a>
      <ul>{{if .ShowEnvDiff}}<li><a href="#env-diff">Differs from dev <span class="count">{{len .EnvDiff}}</span></a></li>{{end}}
        <li><a href="#fill">Values to fill <span class="count">{{len .FillValues}}</span></a></li>
        {{if .Evidence}}<li><a href="#evidence">Repo evidence <span class="count">{{len .Evidence}}</span></a></li>{{end}}
        {{if .NotManaged}}<li><a href="#not-managed">Not managed by Terraform <span class="count">{{len .NotManaged}}</span></a></li>{{end}}
        {{if .Assumed}}<li><a href="#assumptions">Assumptions <span class="count">{{len .Assumed}}</span></a></li>{{end}}
      </ul></li>
    <li><a href="#plan">Plan <span class="count">{{.Total}}</span></a>
      {{if or .Types .PlanText}}<ul>
        {{range .Types}}<li><a href="#{{.ID}}" title="{{.Type}}"><span class="t">{{.Type}}</span> <span class="count">{{len .Changes}}</span></a></li>{{end}}
        {{if .PlanText}}<li><a href="#plan-text">Full plan output</a></li>{{end}}
      </ul>{{end}}
    </li>
    <li><a href="#controls">Checks <span class="count{{if .Blocking}} bad{{end}}">{{len .Blocking}} blocking</span></a>
      {{if .Gates}}<ul>
        <li><a href="#checks-tools">Tools <span class="count">{{len .Gates.Tools}}</span></a></li>
        <li><a href="#checks-blocking">Blocking <span class="count{{if .Blocking}} bad{{end}}">{{len .Blocking}}</span></a></li>
        <li><a href="#checks-accepted">Accepted <span class="count">{{len .Accepted}}</span></a></li>
        {{if .Verified}}<li><a href="#checks-verified">Verified false positives <span class="count">{{len .Verified}}</span></a></li>{{end}}
        <li><a href="#checks-advisory">Advisory <span class="count">{{len .Advisory}}</span></a></li>
      </ul>{{end}}
    </li>
    <li><a href="#review">AI review</a>
      {{with .Review}}<ul>
        <li><a href="#review-summary">Summary</a></li>
        {{if .KeyChanges}}<li><a href="#review-changes">Key changes <span class="count">{{len .KeyChanges}}</span></a></li>{{end}}
        <li><a href="#review-concerns">Concerns <span class="count">{{len .Concerns}}</span></a></li>
        <li><a href="#review-rationale">Rationale</a></li>
      </ul>{{end}}
    </li>
    {{with .Input.Cost}}<li><a href="#cost">Cost <span class="count">${{printf "%.2f" .DailyUSD}}/day</span></a>
      <ul>
        <li><a href="#cost-breakdown">Breakdown <span class="count">{{len .Lines}}</span></a></li>
        {{if .NotEstimated}}<li><a href="#cost-unknown">Not estimated <span class="count">{{len .NotEstimated}}</span></a></li>{{end}}
        <li><a href="#cost-assumptions">Assumptions</a></li>
      </ul></li>{{end}}
    {{if .Remediations}}<li><a href="#remediation">Self-remediation <span class="count">{{len .Remediations}}</span></a></li>{{end}}
    <li><a href="#code">Terraform code <span class="count">{{len .Files}}</span></a>
      {{if .Files}}<ul>{{range .Files}}<li><a href="#{{.ID}}">{{.Name}}</a></li>{{end}}</ul>{{end}}
    </li>
    <li><a href="#spec">Deployment spec</a>
      {{if or .SpecYAML .SpecNotes}}<ul>
        {{if .SpecNotes}}<li><a href="#spec-notes">AI notes <span class="count">{{len .SpecNotes}}</span></a></li>{{end}}
        {{if .SpecYAML}}<li><a href="#spec-yaml">deploy.yaml</a></li>{{end}}
      </ul>{{end}}
    </li>
    <li><a href="#meta">Run metadata</a></li>
  </ul>
</nav>

<main>

<section id="summary" class="block">
  <h2>Overview</h2>
  <p class="lead">The plan, its checks, the AI review and the cost at a glance.</p>

  {{if .NoChanges}}
  <div class="callout">{{if eq .Kind "destroy"}}<b>Nothing to destroy — no resources are deployed.</b> The destroy plan deletes nothing, so no approval is needed.{{else}}<b>No changes — infrastructure already matches.</b> The plan creates, updates, replaces and deletes nothing, so no approval or apply is needed.{{end}}</div>
  {{end}}
  {{if .Gates}}{{if .Gates.Blocked}}<div class="callout bad"><b>Blocked — approval is refused until the blocking findings are fixed.</b> <a href="#checks-blocking">See the blocking findings</a>.</div>{{end}}{{end}}

  {{if not .NoChanges}}<div class="callout{{if eq .Verdict.Class "bad"}} bad{{end}}" id="verdict"><b>Verdict: <span class="tag {{.Verdict.Class}}">{{.Verdict.Decision}}</span></b>{{range $i, $r := .Verdict.Reasons}}{{if $i}};{{end}} {{$r}}{{end}}. <a href="#readiness">Conditions and values to fill</a>.</div>{{end}}

  <div class="metrics">
    <div class="metric accent">
      <div class="label">Plan</div>
      {{if .NoChanges}}<div class="value">No changes</div><div class="sub">{{if eq .Kind "destroy"}}nothing to destroy{{else}}infrastructure already matches{{end}}</div>
      {{else}}<div class="value">{{.Total}} change{{if ne .Total 1}}s{{end}}</div>
      <div class="sub">{{range $a := .ActionKeys}}{{with index $.Counts $a}}<span class="tag {{$a}}">{{sign $a}}{{.}} {{$a}}</span>{{end}}{{end}}{{if .Summary}}{{if .Summary.NoOp}}<span>{{.Summary.NoOp}} unchanged</span>{{end}}{{end}}</div>{{end}}
    </div>
    <div class="metric">
      <div class="label">Checks</div>
      {{if .Gates}}<div class="value{{if .Blocking}} alert{{end}}">{{len .Blocking}} blocking</div>
      <div class="sub">{{len .Accepted}} accepted (risk register){{if .Verified}} · {{len .Verified}} verified false positive{{end}} · {{len .Advisory}} advisory</div>
      {{else}}<div class="value muted">—</div><div class="sub">checks did not run for this plan</div>{{end}}
    </div>
    <div class="metric">
      <div class="label">AI review</div>
      {{with .Review}}<div class="value">{{title .RiskLevel}} risk</div>
      <div class="sub"><span class="tag {{$.Badge}}">{{human .Recommendation}}</span></div>
      {{else}}<div class="value muted">—</div><div class="sub">no AI review for this run</div>{{end}}
    </div>
    <div class="metric">
      <div class="label">Estimated cost</div>
      {{if .Cost}}<div class="value">{{.Cost}}</div><div class="sub">{{.CostLabel}}{{if .Input.Cost}} · <a href="#cost">breakdown</a>{{end}}</div>
      {{else}}<div class="value muted">—</div><div class="sub">not estimated</div>{{end}}
    </div>
  </div>

  {{if .Review}}<div class="prose"><p>{{.Review.Summary}}</p></div>{{end}}

  <div class="table-wrap" style="margin-top:18px"><table class="kv">
    <tr><td>Application</td><td>{{.App}}</td></tr>
    <tr><td>Environment</td><td>{{.Environment}}</td></tr>
    <tr><td>Target</td><td>{{.Target}}{{if .TargetName}} ({{.TargetName}}){{end}}</td></tr>
    <tr><td>Run</td><td>{{.RunID}} ({{.Kind}}) · report generated {{.Generated}}</td></tr>
    <tr><td>Status</td><td>{{if .Status}}{{.Status}}{{else}}{{.State.Label}}{{end}}</td></tr>
    <tr><td>Plan fingerprint (SHA-256)</td><td class="mono">{{.Fingerprint}}</td></tr>
    {{if .Cost}}<tr><td>Estimated cost</td><td>{{.Cost}}</td></tr>{{end}}
    <tr><td>How to approve</td><td>{{if .NoChanges}}Nothing to approve: infra-pilot skips approval and apply when the plan has no changes. {{end}}<span class="cmd">infra-pilot apply --app {{.App}}</span></td></tr>
  </table></div>

  {{if .Summary}}{{if .Summary.Risky}}
  <h3 id="destructive">Destructive changes <span class="n">({{len .Summary.Risky}})</span></h3>
  <ul class="list">{{range .Summary.Risky}}<li><span class="mono">{{.Address}}</span> <span class="tag delete">{{join .Actions}}</span></li>{{end}}</ul>
  {{end}}{{end}}
</section>

<section id="readiness" class="block">
  <h2>Before you approve <span class="tag {{.Verdict.Class}}">{{.Verdict.Decision}}</span></h2>
  <p class="lead">Derived by code from the checks, the environment profile and the reviewed spec, not by the AI.</p>
  {{if .ShowEnvDiff}}
  <h3 id="env-diff">How this environment differs from dev <span class="n">({{len .EnvDiff}})</span></h3>
  {{if .EnvDiff}}<div class="table-wrap"><table><thead><tr><th>Setting</th><th>dev</th><th>{{.Environment}}</th><th>Why (enforced by)</th></tr></thead><tbody>
  {{range .EnvDiff}}<tr><td>{{.Setting}}</td><td class="c-muted">{{.Dev}}</td><td>{{.Env}}</td><td class="c-muted">{{.Why}}</td></tr>{{end}}</tbody></table></div>{{else}}<p class="empty">No profile setting differs from dev.</p>{{end}}
  {{end}}
  <h3 id="fill">Values to fill <span class="n">({{len .FillValues}})</span></h3>
  {{if .FillValues}}<p>Names only; each command reads the value silently from your terminal. Never paste a value into a file, a review or a chat.</p>
  <div class="table-wrap"><table><thead><tr><th>Secret</th><th>Command</th><th>Why</th></tr></thead><tbody>
  {{range .FillValues}}<tr><td class="mono">{{.Name}}</td><td class="mono">{{.Command}}</td><td class="c-muted">{{.Why}}</td></tr>{{end}}</tbody></table></div>{{else}}<p class="empty">None: no secret needs a hand-filled value.</p>{{end}}
  {{if .SecretsGen}}<p class="c-muted">Generated by Terraform (random, stored in the secret store; nothing to fill): {{join .SecretsGen}}.</p>{{end}}
  {{if .Evidence}}<h3 id="evidence">Repo evidence <span class="n">({{len .Evidence}})</span></h3>
  <ul class="list prose">{{range .Evidence}}<li><span class="mono">{{join .Citations}}</span>: {{.Note}}</li>{{end}}</ul>{{end}}
  {{if .NotManaged}}<h3 id="not-managed">Not managed by Terraform <span class="n">({{len .NotManaged}})</span></h3>
  <ul class="list prose">{{range .NotManaged}}<li>{{.}}</li>{{end}}</ul>{{end}}
  {{if .Assumed}}<h3 id="assumptions">Assumptions <span class="n">({{len .Assumed}})</span></h3>
  <ul class="list prose">{{range .Assumed}}<li>{{.}}</li>{{end}}</ul>{{end}}
</section>

<section id="plan" class="block">
  <h2>Plan</h2>
  <p class="lead">Every resource change, grouped by resource type (types with destructive changes first). Expand a resource to see its attributes (before → after). Sensitive and secret-looking values are hidden.</p>
  {{if not .Types}}<p class="empty">{{if eq .Kind "destroy"}}Nothing to destroy.{{else}}No changes — infrastructure already matches the code.{{end}}</p>
  {{else}}
  <div class="table-wrap"><table>
    <thead><tr><th>Resource type</th><th class="num">Create</th><th class="num">Update</th><th class="num">Replace</th><th class="num">Delete</th></tr></thead>
    <tbody>{{range $g := .Types}}<tr><td class="mono"><a href="#{{$g.ID}}">{{$g.Type}}</a></td>
      {{range $a := $.ActionKeys}}<td class="num">{{with index $g.Counts $a}}<span class="tag {{$a}}">{{.}}</span>{{else}}<span class="c-zero">0</span>{{end}}</td>{{end}}</tr>{{end}}</tbody>
  </table></div>
  {{end}}
  {{range .Types}}
    <h3 id="{{.ID}}"><span class="mono">{{.Type}}</span> <span class="n">({{len .Changes}})</span></h3>
    {{range .Changes}}{{$act := .Action}}
    <details class="resource {{.Action}}"><summary><span class="tag action {{.Action}}">{{.Action}}</span><span class="addr grow">{{.Address}}</span><span class="meta">{{.Module}}</span></summary>
      <div class="body">{{if not .Attrs}}<p class="empty">No attribute details.</p>{{else}}
      <div class="table-wrap"><table class="attr"><thead><tr><th>Attribute</th>{{if ne $act "create"}}<th>Before</th>{{end}}{{if ne $act "delete"}}<th>After</th>{{end}}</tr></thead><tbody>
      {{range .Attrs}}<tr><td>{{.Name}}</td>
        {{if ne $act "create"}}<td class="{{if .Masked}}masked{{else}}before{{end}}">{{if multi .Before}}<pre>{{.Before}}</pre>{{else}}{{.Before}}{{end}}</td>{{end}}
        {{if ne $act "delete"}}<td class="{{if .Masked}}masked{{end}}">{{if multi .After}}<pre>{{.After}}</pre>{{else}}{{.After}}{{end}}</td>{{end}}</tr>{{end}}
      </tbody></table></div>{{end}}</div>
    </details>{{end}}
  {{end}}
  {{if .PlanText}}
  <h3 id="plan-text">Full plan output</h3>
  <details><summary><span class="grow">Full <code>terraform show</code> output (plan.txt)</span><button type="button" class="copy" data-copy="plan-text-body">Copy</button></summary>
    <pre class="plain" id="plan-text-body">{{.PlanText}}</pre></details>
  {{end}}
</section>

<section id="controls" class="block">
  <h2>Checks {{if .Gates}}{{if .Blocking}}<span class="tag bad">{{len .Blocking}} blocking</span>{{else}}<span class="tag good">no blocking findings</span>{{end}}{{end}}</h2>
  <p class="lead">Automated controls on the plan: linters, policy and security scanners, secret scanning and cost. Blocking findings refuse approval; accepted findings are covered by the risk register; advisory findings are informational.</p>
  {{if .Gates}}
  <h3 id="checks-tools">Tools <span class="n">({{len .Gates.Tools}})</span></h3>
  <div class="table-wrap"><table><thead><tr><th>Control</th><th>Result</th><th class="num">Findings</th><th>Detail</th></tr></thead><tbody>
  {{range .Gates.Tools}}<tr><td>{{.Tool}}</td><td><span class="tag {{if eq .Status "passed"}}good{{else if eq .Status "error" "failed" "blocked"}}bad{{else if eq .Status "findings"}}warn{{else}}neutral{{end}}">{{.Status}}</span></td><td class="num">{{.Findings}}</td><td class="c-muted">{{.Detail}}</td></tr>{{end}}
  </tbody></table></div>

  <h3 id="checks-blocking" class="{{if .Blocking}}c-bad{{end}}">Blocking findings <span class="n">({{len .Blocking}})</span></h3>
  {{if .Blocking}}<div class="table-wrap"><table><thead><tr><th>Tool</th><th>ID</th><th>Severity</th><th>Resource</th><th>Finding</th></tr></thead><tbody>
  {{range .Blocking}}<tr><td>{{.Tool}}</td><td class="id">{{.ID}}</td><td class="sev sev-{{.Severity}}">{{.Severity}}</td><td class="mono">{{.Resource}}</td><td>{{.Title}}</td></tr>{{end}}</tbody></table></div>{{else}}<p class="empty">None.</p>{{end}}

  <h3 id="checks-accepted">Accepted by the risk register <span class="n">({{len .Accepted}})</span></h3>
  {{if .Accepted}}<div class="table-wrap"><table><thead><tr><th>Tool</th><th>ID</th><th>Resource</th><th>Finding</th><th>Accepted because</th></tr></thead><tbody>
  {{range .Accepted}}<tr><td>{{.Tool}}</td><td class="id">{{.ID}}</td><td class="mono">{{.Resource}}</td><td>{{.Title}}</td><td class="c-muted">{{.Accepted}}</td></tr>{{end}}</tbody></table></div>{{else}}<p class="empty">None.</p>{{end}}

  {{if .Verified}}<h3 id="checks-verified">Verified false positives <span class="n">({{len .Verified}})</span></h3>
  <p class="c-muted">Scanner findings the plan itself disproves (the setting lives on a separate, linked resource). Only the split-S3 Trivy IDs are re-checked; missing evidence leaves a finding blocking.</p>
  <div class="table-wrap"><table><thead><tr><th>Tool</th><th>ID</th><th>Resource</th><th>Finding</th><th>Evidence in the plan</th></tr></thead><tbody>
  {{range .Verified}}<tr><td>{{.Tool}}</td><td class="id">{{.ID}}</td><td class="mono">{{.Resource}}</td><td>{{.Title}}</td><td class="c-muted">{{.Verified}}</td></tr>{{end}}</tbody></table></div>{{end}}

  <h3 id="checks-advisory">Advisory <span class="n">({{len .Advisory}})</span></h3>
  {{if .Advisory}}<div class="table-wrap"><table><thead><tr><th>Tool</th><th>ID</th><th>Severity</th><th>Resource</th><th>Finding</th></tr></thead><tbody>
  {{range .Advisory}}<tr><td>{{.Tool}}</td><td class="id">{{.ID}}</td><td class="sev sev-{{.Severity}}">{{.Severity}}</td><td class="mono">{{.Resource}}</td><td>{{.Title}}</td></tr>{{end}}</tbody></table></div>{{else}}<p class="empty">None.</p>{{end}}
  {{else}}<p class="empty">Controls did not run for this plan.</p>{{end}}
</section>

<section id="review" class="block">
  <h2>AI risk review {{with .Review}}<span class="tag {{$.Badge}}">{{human .Recommendation}}</span>{{end}}</h2>
  {{with .Review}}
  <p class="lead">Risk: <b class="risk-{{.RiskLevel}}">{{.RiskLevel}}</b> · recommendation: {{human .Recommendation}}</p>
  {{if .Overridden}}<div class="callout bad">{{.Overridden}}</div>{{end}}
  <h3 id="review-summary">Summary</h3>
  <div class="prose"><p>{{.Summary}}</p></div>
  {{if .KeyChanges}}<h3 id="review-changes">Key changes <span class="n">({{len .KeyChanges}})</span></h3><ul class="list prose">{{range .KeyChanges}}<li>{{.}}</li>{{end}}</ul>{{end}}
  <h3 id="review-concerns">Concerns <span class="n">({{len .Concerns}})</span></h3>
  {{if .Concerns}}<div class="table-wrap"><table><thead><tr><th>Severity</th><th>Area</th><th>Issue</th><th>Recommendation</th></tr></thead><tbody>
  {{range .Concerns}}<tr><td class="sev sev-{{.Severity}}">{{.Severity}}</td><td>{{.Area}}</td><td>{{.Issue}}</td><td>{{.Recommendation}}</td></tr>{{end}}</tbody></table></div>{{else}}<p class="empty">None.</p>{{end}}
  <h3 id="review-rationale">Rationale</h3>
  <div class="prose"><p>{{.Rationale}}</p></div>
  {{else}}<p class="empty">No AI review for this run.</p>{{end}}
</section>

{{with .Input.Cost}}
<section id="cost" class="block">
  <h2>Cost {{if .Destroy}}<span class="tag good">saving</span>{{end}}</h2>
  <p class="lead">{{if .Destroy}}What stops costing money when this plan is applied{{else}}What the infrastructure costs while it runs after this plan is applied{{end}}: <b>{{$.Cost}}</b>. Source: {{.Label}}.{{if .Infracost}} The breakdown below is the built-in estimate (built-in total ${{printf "%.2f" .MonthlyUSD}}/month).{{end}}{{if .RemovedUSD}} Resources this plan deletes stop about ${{printf "%.2f" .RemovedUSD}}/month.{{end}}</p>
  {{with .TopLines 3}}<p>Biggest cost drivers: {{range $i, $l := .}}{{if $i}}, {{end}}<b>{{$l.Label}}</b> ${{printf "%.2f" $l.DailyUSD}}/day{{end}}.</p>{{end}}
  <h3 id="cost-breakdown">Breakdown <span class="n">({{len .Lines}})</span></h3>
  {{if .Lines}}<div class="table-wrap"><table><thead><tr><th>Resource</th><th>Type</th><th class="num">Count</th><th>Priced as</th><th class="num">Per day</th><th class="num">Per month</th></tr></thead><tbody>
  {{range .Lines}}<tr><td>{{.Label}}</td><td class="mono">{{.Type}}</td><td class="num">{{.Count}}</td><td class="c-muted">{{.Basis}}</td><td class="num">{{if .Usage}}usage-based{{else}}${{printf "%.2f" .DailyUSD}}{{end}}</td><td class="num">{{if .Usage}}$0 fixed{{else}}${{printf "%.2f" .MonthlyUSD}}{{end}}</td></tr>{{end}}
  <tr><td><b>Total</b></td><td></td><td></td><td></td><td class="num"><b>${{printf "%.2f" .DailyUSD}}</b></td><td class="num"><b>${{printf "%.2f" .MonthlyUSD}}</b></td></tr>
  </tbody></table></div>{{else}}<p class="empty">No resources with a known price.</p>{{end}}
  {{if .NotEstimated}}<h3 id="cost-unknown">Not estimated <span class="n">({{len .NotEstimated}})</span></h3>
  <p class="c-muted">Resource types the built-in price table does not know. They are not guessed: the real cost is higher by whatever these cost.</p>
  <ul class="list">{{range .NotEstimated}}<li class="mono">{{.}}</li>{{end}}</ul>{{end}}
  <h3 id="cost-assumptions">Assumptions</h3>
  <ul class="list prose">{{range .Assumptions}}<li>{{.}}</li>{{end}}</ul>
</section>
{{end}}

{{if .Remediations}}
<section id="remediation" class="block">
  <h2>Self-remediation attempts</h2>
  <p class="lead">Rounds in which the agent fixed its own Terraform after the checks blocked the plan.</p>
  <div class="table-wrap"><table><thead><tr><th>#</th><th>Trigger</th><th>Asked to fix</th><th>What the agent changed</th><th>Result</th><th>Time</th></tr></thead><tbody>
  {{range .Remediations}}<tr><td>{{.N}}</td><td>{{.Trigger}}</td><td><ul class="list">{{range .Findings}}<li>{{.}}</li>{{end}}</ul></td>
  <td><ul class="list">{{range .Notes}}<li>{{.}}</li>{{end}}</ul>{{if .SpecChanges}}<p class="c-bad"><b>Needs a deploy.yaml change by the engineer.</b></p>{{end}}</td><td>{{.Result}}</td><td>{{dur .Duration}}</td></tr>{{end}}
  </tbody></table></div>
</section>
{{end}}

<section id="code" class="block">
  <h2>Terraform code</h2>
  <p class="lead">The exact files that produced this plan. <code>main.tf</code> is written by the AI from the module library; the others are generated deterministically.</p>
  {{range .Files}}
  <details id="{{.ID}}" {{if eq .Name "main.tf"}}open{{end}}><summary><span class="addr grow">{{.Name}}</span><span class="meta">{{len (lines .Content)}} lines</span><button type="button" class="copy" data-copy="{{.ID}}-src">Copy</button></summary>
  <div class="code"><table id="{{.ID}}-src">
  {{range $i, $l := lines .Content}}<tr><td class="ln">{{inc $i}}</td><td class="src">{{$l}}</td></tr>{{end}}</table></div></details>
  {{else}}<p class="empty">No Terraform files found.</p>{{end}}
</section>

<section id="spec" class="block">
  <h2>Deployment spec</h2>
  <p class="lead">deploy.yaml: drafted by the AI from the repository profile; reviewable and editable.</p>
  {{if .SpecNotes}}<h3 id="spec-notes">AI notes and assumptions <span class="n">({{len .SpecNotes}})</span></h3><ul class="list prose">{{range .SpecNotes}}<li>{{.}}</li>{{end}}</ul>{{end}}
  {{if .SpecYAML}}<details id="spec-yaml"><summary><span class="addr grow">deploy.yaml</span><span class="meta">{{len (lines .SpecYAML)}} lines</span><button type="button" class="copy" data-copy="spec-yaml-src">Copy</button></summary><div class="code"><table id="spec-yaml-src">
  {{range $i, $l := lines .SpecYAML}}<tr><td class="ln">{{inc $i}}</td><td class="src">{{$l}}</td></tr>{{end}}</table></div></details>{{else}}<p class="empty">No spec file.</p>{{end}}
</section>

<section id="meta" class="block">
  <h2>Run metadata</h2>
  <div class="table-wrap"><table class="kv">
    <tr><td>Run started</td><td>{{.Started.Format "2006-01-02 15:04:05 MST"}}</td></tr>
    <tr><td>Outcome</td><td>{{.Outcome}}</td></tr>
    {{range .Meta}}<tr><td>{{index . 0}}</td><td>{{index . 1}}</td></tr>{{end}}
  </table></div>
</section>

</main>
</div>
<footer>infra-pilot · a snapshot of run {{.RunID}} · approval binds to plan fingerprint {{short .Fingerprint}}</footer>
<script>
(function () {
  // Scroll-spy: highlight the table-of-contents entry of the section in view.
  var links = Array.prototype.slice.call(document.querySelectorAll("#toc a[href^='#']"));
  var byId = {};
  var targets = [];
  links.forEach(function (a) {
    var id = decodeURIComponent(a.getAttribute("href").slice(1));
    var el = document.getElementById(id);
    if (el) { byId[id] = a; targets.push(el); }
  });
  function spy() {
    var current = null;
    var line = Math.max(120, window.innerHeight * 0.3);
    for (var i = 0; i < targets.length; i++) {
      if (targets[i].getBoundingClientRect().top <= line) { current = targets[i]; }
    }
    if (!current && targets.length) { current = targets[0]; }
    links.forEach(function (a) { a.classList.remove("active"); });
    if (current) {
      var a = byId[current.id];
      a.classList.add("active");
      var ul = a.parentElement ? a.parentElement.parentElement : null;
      var parent = ul ? ul.closest("li") : null;
      if (parent && parent.firstElementChild) { parent.firstElementChild.classList.add("active"); }
    }
  }
  var ticking = false;
  window.addEventListener("scroll", function () {
    if (!ticking) { ticking = true; window.requestAnimationFrame(function () { spy(); ticking = false; }); }
  }, { passive: true });
  window.addEventListener("resize", spy);
  spy();

  // Narrow screens: close the top menu after a jump.
  var toggle = document.getElementById("toc-toggle");
  links.forEach(function (a) { a.addEventListener("click", function () { if (toggle) { toggle.checked = false; } }); });

  // Following a link to a collapsed block opens it.
  function openTarget() {
    var id = decodeURIComponent(location.hash.slice(1));
    var el = id ? document.getElementById(id) : null;
    if (el && el.tagName === "DETAILS") { el.open = true; }
  }
  window.addEventListener("hashchange", openTarget);
  openTarget();

  // Copy buttons: copy the source text of a block (code tables without the line numbers).
  function sourceText(el) {
    if (el.tagName === "TABLE") {
      var cells = el.querySelectorAll("td.src");
      var out = [];
      for (var i = 0; i < cells.length; i++) { out.push(cells[i].textContent); }
      return out.join("\n") + "\n";
    }
    return el.textContent;
  }
  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(ta);
  }
  Array.prototype.forEach.call(document.querySelectorAll("button.copy"), function (btn) {
    btn.addEventListener("click", function (ev) {
      ev.preventDefault(); ev.stopPropagation();
      var el = document.getElementById(btn.getAttribute("data-copy"));
      if (!el) { return; }
      var text = sourceText(el);
      var done = function () {
        btn.textContent = "Copied"; btn.classList.add("done");
        setTimeout(function () { btn.textContent = "Copy"; btn.classList.remove("done"); }, 1500);
      };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text); done(); });
      } else { fallbackCopy(text); done(); }
    });
  });

  // Print everything: expand collapsed blocks before printing, restore afterwards.
  var reopened = [];
  window.addEventListener("beforeprint", function () {
    Array.prototype.forEach.call(document.querySelectorAll("details:not([open])"), function (d) { d.open = true; reopened.push(d); });
  });
  window.addEventListener("afterprint", function () {
    reopened.forEach(function (d) { d.open = false; });
    reopened = [];
  });
})();
</script>
</body>
</html>
`
