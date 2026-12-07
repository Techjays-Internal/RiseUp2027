// Luna web UI. Plain JavaScript, no framework. The server checks every fix; this page shows and asks.

// System tints, kept faint so the drawing reads as cream line work; one accent marks the selected clash.
const COLORS = {
  structure: "#9b9a8f", hvac: "#7d9cc4", plumbing: "#7fb08a",
  drainage: "#a88a6a", fire: "#c47a7a", electrical: "#cfae6c",
};
const LINE = "#FFFDE0";
const HIGHLIGHT = "#FF5A36";
const SVG_NS = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);

let scene = null;     // the current scene from the server, with its clashes
let selected = null;  // the selected clash

// ---------------------------------------------------------------- small helpers

function h(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) n[k] = v;
    else if (k === "class") n.className = v;
    else n.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) n.append(k);
  return n;
}

function svgEl(tag, attrs = {}, text) {
  const n = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (text != null) n.textContent = text;
  return n;
}

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(detailText(data.detail) || `${r.status} ${r.statusText}`);
  return data;
}

function detailText(d) {
  if (!d) return "";
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x) => x.msg || JSON.stringify(x)).join("; ");
  return [d.message, d.verify && d.verify.summary].filter(Boolean).join(" ");
}

function setStatus(text, bad = false) {
  $("status").textContent = text;
  $("status").className = "status" + (bad ? " bad" : "");
}

const signed = (n) => (n > 0 ? `+${n}` : `−${Math.abs(n)}`);

function editText(e) {
  if (e.op === "move") {
    const parts = ["dx", "dy", "dz"].filter((k) => e[k]).map((k) => `${k} ${signed(e[k])}`);
    return `Move ${e.element} ${parts.join(", ") || "by 0"} mm`;
  }
  if (e.op === "resize") return `Resize ${e.element} to ${e.width} × ${e.height} mm`;
  if (e.op === "opening") return `Web opening in ${e.host} for ${e.through}`;
  return JSON.stringify(e);
}

// ---------------------------------------------------------------- scene and clashes

async function loadScene(id) {
  try {
    showScene(await api(`/api/scenes/${encodeURIComponent(id)}`), true);
  } catch (e) {
    setStatus(`Could not load ${id}: ${e.message}`, true);
  }
}

function showScene(s, fillRequest = false) {
  const changed = !scene || scene.id !== s.id;
  scene = s;
  $("scene").value = s.id;
  $("scene-desc").textContent = s.description;
  const keep = selected && !changed && s.clashes.find((c) => c.id === selected.id);
  selected = keep || s.clashes[0] || null;
  if (fillRequest && selected) $("request").value = `Fix clash ${selected.id}`;
  renderClashes();
  renderApplied();
  draw();
}

function renderClashes() {
  const ul = $("clashes");
  ul.replaceChildren();
  if (!scene.clashes.length) {
    ul.append(h("li", { class: "muted" }, "No clashes. This model is clear."));
    return;
  }
  for (const c of scene.clashes) {
    const detail = c.kind === "hard"
      ? `overlap ${c.overlap_mm.join(" × ")} mm`
      : `gap ${c.gap_mm} mm, needs ${c.required_mm} mm`;
    const btn = h("button", {
      type: "button",
      class: "clash" + (selected && selected.id === c.id ? " selected" : ""),
      onclick: () => {
        selected = c;
        $("request").value = `Fix clash ${c.id}`;
        renderClashes();
        draw();
      },
    },
      h("strong", {}, c.id), h("span", { class: `tag ${c.kind}` }, c.kind),
      h("small", {}, `${c.a} · ${c.a_name}`),
      h("small", {}, `${c.b} · ${c.b_name}`),
      h("small", {}, detail));
    ul.append(h("li", {}, btn));
  }
}

function renderApplied() {
  const box = $("applied");
  box.replaceChildren();
  if (!scene.applied || !scene.applied.length) return;
  box.append("Applied here (Reset to undo):",
    h("ul", {}, scene.applied.map((a) => h("li", {}, `${a.clash_id} · ${a.title || a.edits.map(editText).join("; ")}`))));
}

async function resetScene() {
  if (!scene) return;
  try {
    showScene(await api(`/api/scenes/${encodeURIComponent(scene.id)}/reset`, {}));
    setStatus(`${scene.id} reloaded from its file.`);
  } catch (e) {
    setStatus(`Reset failed: ${e.message}`, true);
  }
}

// ---------------------------------------------------------------- drawings

function sectionAxis() {
  const v = $("section-axis").value;
  if (v === "x") return 0;
  if (v === "y") return 1;
  if (selected) {  // auto: run along the service in the selected clash
    const pair = [selected.a, selected.b].map((id) => scene.elements.find((e) => e.id === id));
    const service = pair.find((e) => e && e.system !== "structure") || pair[0];
    for (const e of [service, ...pair]) if (e && e.axis !== "z") return e.axis === "y" ? 1 : 0;
  }
  return 0;
}

function draw() {
  if (!scene) return;
  const hi = new Set(selected ? [selected.a, selected.b] : []);
  drawView($("plan"), 0, 1, hi, null, null, 236);

  // The section is cut to the selected clash, so a long run stays readable at true scale.
  const ax = sectionAxis();
  let range = null;
  if (selected) {
    const [a, b] = [selected.a, selected.b].map((id) => scene.elements.find((e) => e.id === id).box);
    let lo = Math.max(a.min[ax], b.min[ax]), hiEnd = Math.min(a.max[ax], b.max[ax]);
    if (lo > hiEnd) [lo, hiEnd] = [hiEnd, lo];
    const pad = Math.max(1500, (3000 - (hiEnd - lo)) / 2);
    range = [lo - pad, hiEnd + pad];
  }
  drawView($("section"), ax, 2, hi, scene.void, range, 220);
}

function drawView(svg, hAx, vAx, hi, voidZ, range, maxH) {
  const W = 640, P = 26;
  const els = scene.elements;
  let x0 = Math.min(...els.map((e) => e.box.min[hAx])), x1 = Math.max(...els.map((e) => e.box.max[hAx]));
  let y0 = Math.min(...els.map((e) => e.box.min[vAx])), y1 = Math.max(...els.map((e) => e.box.max[vAx]));
  if (range) [x0, x1] = [Math.max(x0, range[0]), Math.min(x1, range[1])];
  if (voidZ) [y0, y1] = [Math.min(y0, voidZ.bottom), Math.max(y1, voidZ.top)];
  const mx = (x1 - x0) * 0.03 || 100, my = (y1 - y0) * 0.08 || 100;
  [x0, x1, y0, y1] = [x0 - mx, x1 + mx, y0 - my, y1 + my];

  const s = Math.min((W - 2 * P) / (x1 - x0), (maxH - 2 * P) / (y1 - y0));
  const H = Math.round((y1 - y0) * s + 2 * P);
  const ox = (W - (x1 - x0) * s) / 2;
  const X = (v) => ox + (v - x0) * s;
  const Y = (v) => P + (y1 - v) * s;  // y up

  svg.replaceChildren();
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);

  if (voidZ) {
    for (const [z, name] of [[voidZ.top, "void top"], [voidZ.bottom, "void bottom"]]) {
      svg.append(svgEl("line", {
        x1: 0, x2: W, y1: Y(z), y2: Y(z), stroke: LINE, "stroke-opacity": 0.5, "stroke-dasharray": "5 4",
      }));
      svg.append(svgEl("text", { x: W - 6, y: Y(z) - 4, "text-anchor": "end", class: "dim" }, `${name} ${z}`));
    }
  }

  // Structure first, then services from low to high, highlighted ones last.
  const order = [...els].sort((a, b) =>
    (hi.has(a.id) - hi.has(b.id)) || ((a.system !== "structure") - (b.system !== "structure")) || (a.box.max[2] - b.box.max[2]));
  for (const e of order) {
    const b = e.box, color = COLORS[e.system] || "#999";
    const rx = X(b.min[hAx]), ry = Y(b.max[vAx]);
    const rw = Math.max(2, (b.max[hAx] - b.min[hAx]) * s), rh = Math.max(2, (b.max[vAx] - b.min[vAx]) * s);
    const rect = svgEl("rect", {
      x: rx, y: ry, width: rw, height: rh, fill: color, "fill-opacity": 0.2,
      stroke: hi.has(e.id) ? HIGHLIGHT : LINE, "stroke-opacity": hi.has(e.id) ? 1 : 0.8,
      "stroke-width": hi.has(e.id) ? 2.5 : 1,
    });
    rect.append(svgEl("title", {}, `${e.id} · ${e.name}\nmin ${b.min.join(", ")}  max ${b.max.join(", ")}`));
    svg.append(rect);
  }

  // The selected clash: its overlap (or the gap) in the accent colour, with a small label.
  if (selected) {
    const [a, b] = [selected.a, selected.b].map((id) => els.find((e) => e.id === id).box);
    const lo = [hAx, vAx].map((i) => Math.max(a.min[i], b.min[i]));
    const up = [hAx, vAx].map((i) => Math.min(a.max[i], b.max[i]));
    if (up[0] > lo[0] && up[1] > lo[1]) {
      svg.append(svgEl("rect", {
        x: X(lo[0]), y: Y(up[1]), width: (up[0] - lo[0]) * s, height: (up[1] - lo[1]) * s,
        fill: HIGHLIGHT, "fill-opacity": 0.35,
      }));
    }
    const right = X(Math.max(lo[0], up[0])) + 6, above = Y(Math.max(lo[1], up[1])) - 6;
    svg.append(svgEl("text", { x: Math.min(right, W - 70), y: Math.max(above, 12), class: "hi" }, `${selected.id} ${selected.kind}`));
  }
  // Labels on top, on the visible part of each element: at the start of long runs so crossing ids do not collide.
  for (const e of order) {
    const b = e.box;
    const l = Math.max(X(b.min[hAx]), 4), r = Math.min(X(b.max[hAx]), W - 4);
    const t = Math.max(Y(b.max[vAx]), 12), btm = Math.min(Y(b.min[vAx]), H - 4);
    if (r < l || btm < t) continue;
    const [w, ht] = [r - l, btm - t];
    const at = w > 60 && w >= ht ? { x: l + 6, y: (t + btm) / 2 + 4, "text-anchor": "start" }
      : ht > 60 ? { x: (l + r) / 2, y: t + 16, "text-anchor": "middle" }
      : { x: (l + r) / 2, y: (t + btm) / 2 + 4, "text-anchor": "middle" };
    if (hi.has(e.id)) at.class = "hi";
    svg.append(svgEl("text", at, e.id));
  }

  // Axis names and a 1 m scale bar.
  const names = ["x", "y", "z"];
  svg.append(svgEl("text", { x: 6, y: H - 8, class: "dim" }, `${names[hAx]} → · ${names[vAx]} ↑`));
  const bar = 1000 * s;
  if (bar < W / 3) {
    svg.append(svgEl("line", { x1: W - 8 - bar, x2: W - 8, y1: H - 8, y2: H - 8, stroke: LINE, "stroke-width": 1.5 }));
    svg.append(svgEl("text", { x: W - 8 - bar / 2, y: H - 13, "text-anchor": "middle", class: "dim" }, "1 m"));
  }
}

function renderLegend() {
  $("legend").replaceChildren(...Object.entries(COLORS).map(([name, c]) =>
    h("span", {}, h("i", { style: `background:${c}55;border:1px solid ${LINE}` }), name)),
    h("span", {}, h("i", { style: `border:2px solid ${HIGHLIGHT}` }), "selected clash"));
}

// ---------------------------------------------------------------- asking Luna

async function ask() {
  const request = $("request").value.trim();
  if (!request) { setStatus("Type a request first, for example: Fix clash C1", true); return; }
  $("ask").disabled = true;
  $("steps").replaceChildren();
  $("result").replaceChildren(h("p", { class: "muted" }, "Waiting for Luna…"));
  setStatus("Starting…");
  const runScene = scene.id;
  try {
    const { run_id } = await api("/api/runs", { scene: runScene, request, mode: $("mode").value });
    setStatus(`Luna is working on ${runScene}…`);
    poll(run_id, runScene);
  } catch (e) {
    setStatus(`Could not start: ${e.message}`, true);
    $("ask").disabled = false;
  }
}

async function poll(runId, runScene) {
  let data;
  try {
    data = await api(`/api/runs/${encodeURIComponent(runId)}`);
  } catch (e) {
    setStatus(`Lost the run: ${e.message}`, true);
    $("ask").disabled = false;
    return;
  }
  renderSteps(data.steps);
  if (data.status === "running") { setTimeout(() => poll(runId, runScene), 1500); return; }
  $("ask").disabled = false;
  if (data.status === "error") { setStatus(`The run failed: ${data.error}`, true); return; }
  setStatus(`Done. Trace: runs/${runId}.jsonl`);
  renderResult(data.result || {}, runScene);
}

function stepLine(st) {
  switch (st.type) {
    case "run_start": return [`Started · ${st.mode} · model ${st.model}`, ""];
    case "model_call":
      return [`${st.step} · model → ${st.tool_calls && st.tool_calls.length ? st.tool_calls.join(", ") : "no tool call"}`, ""];
    case "tool_call": {
      const r = st.result || {};
      return [`↳ ${st.name}: ${r.summary || r.error || r.note || (st.ok ? "ok" : "error")}`, st.ok ? "tool" : "tool err"];
    }
    case "run_end":
      return [`Finished · ${st.stopped_reason} · ${st.model_calls} model calls · tokens ${st.input_tokens} in / ${st.output_tokens} out · ${(st.latency_ms / 1000).toFixed(1)} s`, ""];
    default: return [null, ""];
  }
}

function renderSteps(steps) {
  $("steps").replaceChildren(...steps.map(stepLine).filter(([t]) => t).map(([t, cls]) => h("li", { class: cls }, t)));
}

const VERDICTS = { fixed: "Fixed", no_verified_fix: "No verified fix", needs_clarification: "Needs clarification" };

function renderResult(result, runScene) {
  const sub = result.submission || {};
  const verdict = result.verdict || sub.verdict;
  const out = $("result");
  out.replaceChildren(h("p", {},
    h("span", { class: `verdict ${VERDICTS[verdict] ? verdict : "none"}` }, VERDICTS[verdict] || "No answer"),
    VERDICTS[verdict] ? null : h("span", { class: "muted" }, `  stopped: ${result.stopped_reason || "unknown"}`)));
  if (sub.message) out.append(h("p", {}, sub.message));
  if (result.error) out.append(h("p", { class: "status bad" }, result.error));
  for (const opt of sub.options || []) {
    const btn = h("button", { type: "button", class: "primary" }, "Apply");
    btn.onclick = () => applyOption(opt, sub.clash_id, runScene, btn);
    out.append(h("div", { class: "card" },
      h("h3", {}, opt.title),
      h("ul", {}, (opt.edits || []).map((e) => h("li", {}, editText(e)))),
      opt.why ? h("p", {}, opt.why) : null,
      btn));
  }
}

async function applyOption(opt, clashId, runScene, btn) {
  if (!confirm(`Apply '${opt.title}'? This changes the model.`)) return;
  try {
    const s = await api(`/api/scenes/${encodeURIComponent(runScene)}/apply`,
      { clash_id: clashId, edits: opt.edits, title: opt.title });
    showScene(s);
    btn.disabled = true;
    btn.textContent = "Applied";
    setStatus(`Applied '${opt.title}'. ${s.verify.summary}`);
  } catch (e) {
    setStatus(`Not applied. ${e.message}`, true);
  }
}

// ---------------------------------------------------------------- start

async function init() {
  renderLegend();
  $("scene").onchange = () => loadScene($("scene").value);
  $("section-axis").onchange = draw;
  $("reset").onclick = resetScene;
  $("ask").onclick = ask;
  try {
    const list = await api("/api/scenes");
    $("scene").replaceChildren(...list.map((s) => new Option(`${s.id} · ${s.title}`, s.id)));
    if (list.length) await loadScene(list[0].id);
  } catch (e) {
    setStatus(`Could not load scenes: ${e.message}`, true);
  }
}

init();
