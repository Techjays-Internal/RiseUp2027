// Forkcast web app: voice-first live session (camera optional), Today panel, nudges.
import { mergeTranscript } from "/static/transcript.js";
import {
  GLASS_ML, TOKEN_HELP, activityLabel, apiHeaders, attemptAfter, cleanName, closeAction, detachSocket,
  dropUser, helloMessage, isSilentMic, kcalText, levelPercent, mealView, nudgeFollowUp, nudgeView, parseStoredUser,
  parseStoredUsers, peakLevel, playsOutOnClose, profileFacts, readyText, refreshesToday, registerError, rememberUser,
  statusText, takeToken, toolDoneLabel, unseenNudges, validUser, waterView, wsUrl,
} from "/static/ui.js";

const KEY_USER = "forkcast.user";     // the current user: { id, name } as the server issued it
const KEY_USERS = "forkcast.users";   // everyone who has used Forkcast on this device
const KEY_TOKEN = "forkcast.token";
const KEY_NOTIFY_ASKED = "forkcast.notifyAsked";
const MIC_CHECK_MS = 6000;   // after this long with only silence, say the mic is silent
const FRAME_MS = 1000;       // ≤ 1 fps, as the Live API asks
const FRAME_LONG_SIDE = 768;
const JPEG_QUALITY = 0.7;
const POLL_MS = 60000;
const ACTIVITY_MS = 2500;

const $ = (id) => document.getElementById(id);
const els = Object.fromEntries([
  "banner", "welcome", "nameForm", "nameInput", "nameError", "nameCancel", "nameSubmit", "nameLabel",
  "welcomeTitle", "welcomeLede", "userList",
  "app", "userChip", "userName", "userInitial", "stage", "video", "status", "activity", "stageText", "caption",
  "start", "stop", "camera", "micLevel", "transcript", "say", "sayText", "sayBtn",
  "todayDate", "total", "waterBar", "waterFill", "waterText", "addGlass", "meals", "facts", "memories",
  "deleteData", "confirmDelete", "deleteName", "toasts",
].map((id) => [id, $(id)]));

// ---------- local storage (may be unavailable in private modes) ----------
const local = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* keep going without it */ } },
  remove(k) { try { localStorage.removeItem(k); } catch { /* nothing to remove */ } },
};

// Read ?token= once, keep it, and take it out of the address bar.
{
  const { token, url } = takeToken(location.href);
  if (token) local.set(KEY_TOKEN, token);
  if (url) history.replaceState(history.state, "", url);
}
const accessToken = () => local.get(KEY_TOKEN);
// Ids from before server-issued users (derived from the name) fail validation and are dropped.
let user = parseStoredUser(local.get(KEY_USER));
let users = parseStoredUsers(local.get(KEY_USERS));
if (user && !users.some((u) => u.id === user.id)) users = rememberUser(users, user);

function saveUsers() {
  if (user) local.set(KEY_USER, JSON.stringify(user)); else local.remove(KEY_USER);
  local.set(KEY_USERS, JSON.stringify(users));
}
saveUsers();   // write back the cleaned state, dropping any pre-fix id

// ---------- small UI helpers ----------
function showBanner(text) { els.banner.textContent = text; els.banner.hidden = false; }
function hideBanner() { els.banner.hidden = true; }

function setStatus(state, attempt) {
  els.status.textContent = statusText(state, attempt);
  els.status.className = `status ${state}`;
}

const STAGE_TEXT = {
  idle: "Press Start talking. Forkcast says hello first.",
  connecting: "Connecting…",
  reconnecting: "The connection dropped. Reconnecting…",
};
function setStage(mode, text) {
  els.stage.dataset.mode = mode;
  els.stageText.textContent = text ?? STAGE_TEXT[mode] ?? els.stageText.textContent;
}

function setLevel(which, level) {
  els.stage.style.setProperty(`--${which}`, (levelPercent(level) / 100).toFixed(2));
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

function toBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  }
  return btoa(bin);
}
function fromBase64(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out.buffer;
}

// ---------- REST ----------
// The user id and token travel only in headers, never in the URL.
async function api(path, { method = "GET", body } = {}) {
  const json = body !== undefined;
  const res = await fetch(path, {
    method,
    headers: apiHeaders({ user: user.id, token: accessToken(), json }),
    body: json ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401) showBanner(TOKEN_HELP);
  return res;
}

// POST /api/users: the server issues the id. Returns { user } or { error } (never a made-up id).
async function registerUser(name) {
  let res;
  try {
    res = await fetch("/api/users", {
      method: "POST", headers: apiHeaders({ token: accessToken(), json: true }), body: JSON.stringify({ name }),
    });
  } catch {
    return { error: registerError(null) };
  }
  if (!res.ok) return { error: registerError(res.status) };
  const issued = validUser(await res.json().catch(() => null));
  return issued ? { user: issued } : { error: "The server's answer didn't include a user. Try again." };
}

// ---------- session state ----------
const session = {
  active: false,      // between Start and Stop (or giving up)
  live: false,        // the current socket has a live model session
  everLive: false,    // this session went live at least once (only then do we reconnect)
  userStopped: false,
  attempt: 0,         // reconnect try in progress, 0 once the model is heard again
  error: null,        // the last error the server reported in this session
  socketError: false, // the current socket reported an error
  retryTimer: null,
  ws: null,
  helloSent: false,   // the current socket has had its hello; nothing else goes out before it
  cameraOn: false,
  cameraBusy: false,
};
let micStream = null, camStream = null, frameTimer = null;
let micCtx = null, playerCtx = null, playerNode = null;
let onPlayerDrained = null;                     // called once the player has played everything queued
let micCheck = null;                          // { until, max } while checking for a silent mic
const liveLines = { agent: null, user: null };   // transcript lines still being written

function socketOpen() { return session.ws?.readyState === WebSocket.OPEN; }
function send(msg) { if (socketOpen() && session.helloSent) session.ws.send(JSON.stringify(msg)); }

function render() {
  const hadFocus = document.activeElement;
  els.start.hidden = session.active;
  els.stop.hidden = !session.active;
  els.camera.disabled = !session.live || session.cameraBusy;
  els.camera.setAttribute("aria-pressed", String(session.cameraOn));
  els.stage.dataset.camera = session.cameraOn ? "on" : "off";
  els.video.hidden = !session.cameraOn;
  els.sayText.disabled = els.sayBtn.disabled = !socketOpen();
  // Keep keyboard focus on the button that replaced the one just pressed.
  if (hadFocus === els.start && els.start.hidden) els.stop.focus();
  if (hadFocus === els.stop && els.stop.hidden) els.start.focus();
}

// ---------- transcript ----------
function addLine(role, text) {
  const li = el("li", role, text);
  els.transcript.appendChild(li);
  els.transcript.scrollTop = els.transcript.scrollHeight;
  return li;
}
function onTranscript({ role, text, final }) {
  if (!liveLines[role]) liveLines[role] = addLine(role, "");
  liveLines[role].textContent = mergeTranscript(liveLines[role].textContent, { text, final });
  els.transcript.scrollTop = els.transcript.scrollHeight;
  if (role === "agent") {
    els.caption.textContent = liveLines.agent.textContent;
    els.caption.hidden = false;
  }
  if (final) liveLines[role] = null;
}
function endTurn() { liveLines.agent = liveLines.user = null; }

// ---------- tool activity ----------
let activityTimer = null;
function showActivity(text) {
  if (!text) return;
  els.activity.textContent = text;
  els.activity.hidden = false;
  clearTimeout(activityTimer);
  activityTimer = setTimeout(() => { els.activity.hidden = true; }, ACTIVITY_MS);
}
function onToolCall({ name, args }) { showActivity(activityLabel(name, args)); }
function onTool({ name, response }) {
  showActivity(toolDoneLabel(name, response));
  if (refreshesToday(name)) {
    const fresh = name === "log_meal" && response && !response.duplicate ? response.meal_id : undefined;
    refreshToday(fresh);
    refreshProfile();
  }
}

// ---------- Today panel ----------
let waterGoal = null;

function renderWater(ml, goal) {
  const v = waterView(ml, goal);
  els.waterFill.style.width = `${v.pct}%`;
  els.waterText.textContent = v.text;
  els.waterBar.setAttribute("aria-valuenow", String(v.pct));
  els.waterBar.setAttribute("aria-valuetext", v.text);
  els.waterBar.style.setProperty("--glasses", String(Math.max(1, Math.round((goal || 2000) / GLASS_ML))));
}

function formatDay(iso) {
  const [y, m, d] = String(iso || "").split("-").map(Number);
  const date = y ? new Date(y, m - 1, d) : new Date();
  return date.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" });
}

function renderMeals(meals, freshId) {
  els.meals.replaceChildren();
  if (!meals.length) {
    els.meals.append(el("li", "empty", "Nothing logged yet. Tell Forkcast what's on your plate."));
    return;
  }
  const fmt = (iso) => new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  for (const m of meals) {
    const v = mealView(m, fmt);
    const li = el("li", m.id === freshId ? "fresh" : "");
    const head = el("div", "meal-head");
    const title = el("span", "meal-label", v.label);
    title.append(el("span", "meal-time", v.time));
    const kcal = el("span", "meal-kcal", v.kcal);
    if (v.estimate) kcal.append(el("em", "estimate", "estimate"));
    head.append(title, kcal);
    li.append(head);
    if (v.items) li.append(el("div", "meal-items", v.items));
    els.meals.append(li);
  }
}

async function refreshToday(freshId) {
  if (!user) return;
  try {
    const res = await api("/api/today");
    if (!res.ok) return;
    const day = await res.json();
    const meals = Array.isArray(day.meals) ? day.meals : [];
    els.todayDate.textContent = formatDay(day.date);
    els.total.textContent = meals.length ? kcalText(day.kcal_low, day.kcal_high) : "0";
    waterGoal = day.water_goal_ml ?? waterGoal;
    renderWater(day.water_ml, waterGoal);
    renderMeals(meals, freshId);
  } catch (e) {
    console.warn("today refresh failed", e);
  }
}

function renderProfile(profile) {
  const facts = profileFacts(profile);
  els.facts.replaceChildren(...facts.flatMap(([k, v]) => [el("dt", "", k), el("dd", "", v)]));
  els.facts.hidden = !facts.length;
  const memories = Array.isArray(profile?.memories) ? profile.memories : [];
  els.memories.replaceChildren();
  if (!memories.length) {
    els.memories.append(el("li", "empty", "Nothing yet. Forkcast learns your habits as you talk."));
    return;
  }
  for (const m of memories) {
    const li = el("li");
    const text = el("span", "mem-text", m.text);
    if (m.kind) text.append(el("span", "mem-kind", m.kind));
    const forget = el("button", "forget");
    forget.type = "button";
    forget.setAttribute("aria-label", `Forget: ${m.text}`);
    forget.title = "Forget this";
    forget.append(icon("x"));
    forget.addEventListener("click", () => forgetMemory(m.id, li, forget));
    li.append(text, forget);
    els.memories.append(li);
  }
}

async function refreshProfile() {
  if (!user) return;
  try {
    const res = await api("/api/profile");
    if (!res.ok) return;
    const profile = await res.json();
    if (profile.water_goal_ml) {
      waterGoal = profile.water_goal_ml;
    }
    renderProfile(profile);
  } catch (e) {
    console.warn("profile refresh failed", e);
  }
}

function refreshAll() { return Promise.all([refreshToday(), refreshProfile()]); }

async function forgetMemory(id, li, button) {
  button.disabled = true;
  try {
    const res = await api(`/api/memories/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (!res.ok && res.status !== 404) throw new Error(`HTTP ${res.status}`);
    li.remove();
    refreshProfile();
  } catch {
    button.disabled = false;
    note("Couldn't forget that. Try again.");
  }
}

async function addGlass() {
  els.addGlass.disabled = true;
  try {
    const res = await api("/api/water", { method: "POST", body: { ml: GLASS_ML } });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const body = await res.json();
    renderWater(body.water_ml, waterGoal);
    refreshToday();
  } catch {
    note("Couldn't log the glass. Try again.");
  } finally {
    els.addGlass.disabled = false;
  }
}

function askDeleteData() {
  els.deleteName.textContent = user.name;
  els.confirmDelete.returnValue = "";
  els.confirmDelete.showModal();
}
async function deleteData() {
  if (session.active) stop();
  try {
    const res = await api("/api/data", { method: "DELETE" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    forgetCurrentUser();
    note("Your data is deleted.");
  } catch {
    note("Couldn't delete your data. Try again.");
  }
}

// ---------- toasts and nudges ----------
function toast({ kind, title, text, actions = [], onAction, onClose }) {
  const box = el("div", title ? "toast" : "toast note");
  box.setAttribute("role", "status");
  if (kind) box.dataset.kind = kind;
  if (title) {
    const head = el("div", "toast-head");
    head.append(el("strong", "", title));
    const close = el("button", "close");
    close.type = "button";
    close.setAttribute("aria-label", "Close");
    close.append(icon("x"));
    close.addEventListener("click", () => { box.remove(); onClose?.(); });
    head.append(close);
    box.append(head, el("p", "", text));
  } else {
    box.textContent = text;
  }
  if (actions.length) {
    const row = el("div", "toast-actions");
    actions.forEach(({ action, label }, i) => {
      const b = el("button", i === 0 ? "btn primary" : "btn", label);
      b.type = "button";
      b.addEventListener("click", () => onAction(action, box));
      row.append(b);
    });
    box.append(row);
  }
  els.toasts.append(box);
  return box;
}
function note(text) {
  const box = toast({ text });
  setTimeout(() => box.remove(), 4000);
}

const seenNudges = new Set();

function notifyHidden(view) {
  if (!document.hidden || !("Notification" in window) || Notification.permission !== "granted") return;
  try {
    const n = new Notification(view.title, { body: view.text, tag: `forkcast-nudge-${view.id}` });
    n.onclick = () => { window.focus(); n.close(); };
  } catch { /* some mobile browsers only notify from a service worker */ }
}

async function replyNudge(id, action, box) {
  box.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  try {
    const res = await api(`/api/nudges/${encodeURIComponent(id)}/reply`, { method: "POST", body: { action } });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    box.remove();
  } catch {
    box.querySelectorAll("button").forEach((b) => { b.disabled = false; });
    note("Couldn't send that. Try again.");
    return;
  }
  if (action === "log_water") refreshToday();
  // "Tell Forkcast" (meal gap): let the user say what they ate.
  switch (nudgeFollowUp(action, session.active)) {
    case "start": start(); break;
    case "focus": els.sayText.focus(); break;
  }
}

async function pollNudges() {
  if (!user) return;
  let body;
  try {
    const res = await api("/api/nudges");
    if (!res.ok) return;              // 404 until the nudges endpoint exists
    body = await res.json();
  } catch { return; }
  const pending = Array.isArray(body?.nudges) ? body.nudges : [];
  // Drop cards for nudges answered elsewhere.
  const ids = new Set(pending.map((n) => String(n.id)));
  els.toasts.querySelectorAll("[data-nudge]").forEach((b) => { if (!ids.has(b.dataset.nudge)) b.remove(); });
  for (const n of unseenNudges(pending, seenNudges)) {
    seenNudges.add(n.id);
    const view = nudgeView(n);
    const box = toast({ kind: n.kind, ...view, onAction: (action, b) => replyNudge(view.id, action, b) });
    box.dataset.nudge = String(view.id);
    notifyHidden(view);
  }
}

function askNotificationsOnce() {
  if (!("Notification" in window) || Notification.permission !== "default" || local.get(KEY_NOTIFY_ASKED)) return;
  local.set(KEY_NOTIFY_ASKED, "1");
  try { Notification.requestPermission()?.catch?.(() => {}); } catch { /* old API */ }
}

// ---------- media ----------
async function startAudio() {
  await playerCtx.audioWorklet.addModule("/static/player-worklet.js");
  playerNode = new AudioWorkletNode(playerCtx, "player");
  playerNode.port.onmessage = (e) => {
    if (e.data === "drained") { const done = onPlayerDrained; onPlayerDrained = null; done?.(); return; }
    setLevel("voice", e.data);
  };
  playerNode.connect(playerCtx.destination);
  await playerCtx.resume();

  micCtx = new AudioContext({ sampleRate: 16000 });
  await micCtx.audioWorklet.addModule("/static/recorder-worklet.js");
  const source = micCtx.createMediaStreamSource(micStream);
  const recorder = new AudioWorkletNode(micCtx, "recorder");
  recorder.port.onmessage = (e) => {
    onMicLevel(peakLevel(e.data));
    send({ type: "audio", data: toBase64(e.data) });
  };
  source.connect(recorder);
  micCheck = { until: Date.now() + MIC_CHECK_MS, max: 0 };
}

function onMicLevel(level) {
  els.micLevel.style.width = `${levelPercent(level)}%`;
  setLevel("mic", level);
  if (!micCheck) return;
  micCheck.max = Math.max(micCheck.max, level);
  if (Date.now() < micCheck.until) return;
  if (isSilentMic(micCheck.max)) {
    addLine("system", "Forkcast is getting no sound from your mic. Check which mic Chrome is using: " +
      "click the mic icon at the right of the address bar.");
  }
  micCheck = null;
}

function startFrames() {
  clearInterval(frameTimer);
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  frameTimer = setInterval(() => {
    const v = els.video;
    if (!session.cameraOn || !v.videoWidth || !socketOpen()) return;
    const scale = Math.min(1, FRAME_LONG_SIDE / Math.max(v.videoWidth, v.videoHeight));
    canvas.width = Math.round(v.videoWidth * scale);
    canvas.height = Math.round(v.videoHeight * scale);
    ctx.drawImage(v, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(async (blob) => {
      if (blob && session.cameraOn) send({ type: "image", data: toBase64(await blob.arrayBuffer()) });
    }, "image/jpeg", JPEG_QUALITY);
  }, FRAME_MS);
}

async function cameraOn() {
  session.cameraBusy = true;
  render();
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "environment", width: { ideal: 1280 }, height: { ideal: 960 } },
    });
  } catch (e) {
    showBanner(`Camera unavailable (${e.name}). Allow camera access for this page in the browser's site settings.`);
    session.cameraBusy = false;
    render();
    return;
  }
  session.cameraBusy = false;
  if (!session.active) { stream.getTracks().forEach((t) => t.stop()); render(); return; }
  camStream = stream;
  camStream.getVideoTracks().forEach((t) => { t.onended = () => cameraOff(); });
  els.video.srcObject = camStream;
  session.cameraOn = true;
  startFrames();
  send({ type: "camera", on: true });
  render();
}

function cameraOff({ notify = true } = {}) {
  clearInterval(frameTimer);
  frameTimer = null;
  camStream?.getTracks().forEach((t) => t.stop());
  camStream = null;
  els.video.srcObject = null;
  const wasOn = session.cameraOn;
  session.cameraOn = false;
  if (notify && wasOn) send({ type: "camera", on: false });
  render();
}

// ---------- live session ----------
// The socket is live. The server says "ready" before its model connection is up, so this
// neither resets the reconnect count nor hides an error banner; hearing the model does.
function markLive(ready) {
  session.live = session.everLive = true;
  if (!session.socketError) setStatus("live");
  if (ready || !els.stage.dataset.mode.startsWith("live")) {
    setStage("live", readyText(ready || { name: null, resumed: session.attempt > 0 }, user.name));
  }
  render();
}

// The model spoke again after a reconnect: the connection works.
function onReconnected() {
  addLine("system", "Reconnected.");
  if (!session.socketError) hideBanner();
}

function onServerError(msg) {
  session.error = msg.message || "Something went wrong with the live session.";
  session.socketError = true;
  showBanner(session.error);
  setStatus("error");
}

function onMessage(ev) {
  let msg;
  try { msg = JSON.parse(ev.data); } catch { return; }
  switch (msg.type) {
    case "ready": markLive(msg); break;
    case "audio":
      if (!session.live) markLive(null);
      playerNode?.port.postMessage(fromBase64(msg.data));
      break;
    case "transcript":
      if (!session.live) markLive(null);
      onTranscript(msg);
      break;
    case "tool_call": onToolCall(msg); break;
    case "tool": onTool(msg); break;
    case "interrupted": playerNode?.port.postMessage("clear"); endTurn(); break;
    case "turn_complete": endTurn(); break;
    case "error": onServerError(msg); break;
  }
  const attempt = attemptAfter(msg, session.attempt);
  if (attempt !== session.attempt) {
    session.attempt = attempt;
    onReconnected();
  }
}

// The URL carries no secrets: who is talking (and the token) go in the first message.
function connect(resume) {
  const ws = new WebSocket(wsUrl(location));
  session.ws = ws;
  session.helloSent = false;
  session.socketError = false;
  let opened = false;
  ws.onopen = () => {
    opened = true;
    ws.send(JSON.stringify(helloMessage({ user: user.id, token: accessToken(), resume })));
    session.helloSent = true;
    if (session.cameraOn) send({ type: "camera", on: true });
    render();
  };
  ws.onmessage = onMessage;
  ws.onerror = () => {};                       // onclose follows with the details
  ws.onclose = (ev) => onSocketClosed(ev, opened);
}

function onSocketClosed(ev, opened) {
  if (session.ws) detachSocket(session.ws);
  session.ws = null;
  session.live = session.helloSent = false;
  const next = session.active ? closeAction({
    code: ev.code, attempt: session.attempt, everLive: session.everLive, userStopped: session.userStopped, opened,
  }) : null;
  if (!playsOutOnClose(next?.action)) playerNode?.port.postMessage("clear");
  endTurn();
  els.caption.hidden = true;
  if (!next) return;

  switch (next.action) {
    case "retry":
      session.attempt = next.attempt;
      setStatus("reconnecting", next.attempt);
      setStage("reconnecting");
      render();
      session.retryTimer = setTimeout(() => {
        session.retryTimer = null;
        if (session.active) connect(true);
      }, next.delay);
      return;
    case "refused":
      addLine("system", "Session ended.");
      fail("Forkcast refused the session. Open your access link again, or pick your name again from the user menu.");
      return;
    case "failed":   // the model failed; another try would fail the same way
      addLine("system", "Session ended.");
      fail(session.error || "Forkcast hit a problem with the live session. Press Start talking to try again.");
      return;
    case "limit":    // the session reached its time or cost cap; let Forkcast's goodbye finish
      addLine("system", "Session ended: it reached its time or cost limit. Press Start talking for a new one.");
      const player = playerNode;
      afterPlayback(() => {
        if (!session.active || playerNode !== player) return;   // stopped, or a new session started
        endSession();
        setStatus("idle");
      });
      return;
    case "gave_up":
      addLine("system", "Couldn't reconnect.");
      fail("Lost the connection to Forkcast. Press Start talking to try again.");
      return;
    case "unreachable":
      fail("Couldn't reach the Forkcast server. Check it is running, then press Start talking.");
      return;
    default: {
      const hadError = els.status.classList.contains("error");
      addLine("system", "Session ended.");
      endSession();
      setStatus(hadError ? "error" : "idle");
    }
  }
}

// Runs done() once the player has played everything queued, or after maxMs at the latest.
function afterPlayback(done, maxMs = 15000) {
  if (!playerNode) { done(); return; }
  let called = false;
  const finish = () => {
    if (called) return;
    called = true;
    clearTimeout(timer);
    if (onPlayerDrained === finish) onPlayerDrained = null;
    done();
  };
  const timer = setTimeout(finish, maxMs);
  onPlayerDrained = finish;
  playerNode.port.postMessage("drain");
}

function endSession() {
  session.active = session.live = session.helloSent = false;
  clearTimeout(session.retryTimer);
  session.retryTimer = null;
  if (session.ws) {
    const w = detachSocket(session.ws);
    session.ws = null;
    try { w.close(1000); } catch { /* already closed */ }
  }
  cameraOff({ notify: false });
  micStream?.getTracks().forEach((t) => t.stop());
  micStream = null;
  for (const c of [micCtx, playerCtx]) c?.close().catch(() => {});
  micCtx = playerCtx = playerNode = null;
  micCheck = null;
  els.micLevel.style.width = "0";
  setLevel("mic", 0);
  setLevel("voice", 0);
  els.caption.hidden = true;
  endTurn();
  setStage("idle");
  render();
}

function fail(message) {
  showBanner(message);
  endSession();
  setStatus("error");
}

async function start() {
  if (session.active || !user) return;
  hideBanner();
  if (!navigator.mediaDevices?.getUserMedia) {
    fail("This page can't reach a microphone. Open it over https or on localhost.");
    return;
  }
  Object.assign(session, {
    active: true, live: false, everLive: false, userStopped: false, attempt: 0, error: null, socketError: false,
  });
  // Ask for the mic first, then notifications, while the click still counts as a user gesture.
  const micRequest = navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  askNotificationsOnce();
  playerCtx = new AudioContext({ sampleRate: 24000 });   // created inside the click so it may play
  setStatus("connecting");
  setStage("connecting", "Getting the mic ready…");
  render();

  try {
    micStream = await micRequest;
  } catch (e) {
    fail(`Microphone unavailable (${e.name}). Allow microphone access for this page in the browser's site settings.`);
    return;
  }
  if (!session.active) { micStream.getTracks().forEach((t) => t.stop()); micStream = null; return; }
  try {
    await startAudio();
  } catch (e) {
    if (!session.active) { micCtx?.close().catch(() => {}); micCtx = null; return; }   // stopped meanwhile
    fail(`Couldn't start audio (${e.name || "error"}). Reload the page and try again.`);
    return;
  }
  if (!session.active) return;
  addLine("system", `Mic: ${micStream.getAudioTracks()[0]?.label || "unknown device"}`);
  setStage("connecting");
  connect(false);
}

function stop() {
  if (!session.active) return;
  session.userStopped = true;
  addLine("system", "Session ended.");
  endSession();
  setStatus("idle");
}

// ---------- who's using it ----------
// Users are issued by the server (POST /api/users) and remembered on this device in
// forkcast.users; a returning user picks their entry. The client never derives an id.
function renderUserList() {
  els.userList.replaceChildren();
  for (const u of users) {
    const pick = el("button", "user-pick");
    pick.type = "button";
    pick.append(el("span", "avatar", u.name.charAt(0).toUpperCase()), el("span", "pick-name", u.name));
    if (user && u.id === user.id) {
      pick.setAttribute("aria-current", "true");
      pick.append(el("span", "now", "Using now"));
    }
    pick.addEventListener("click", () => selectUser(u));
    const li = el("li");
    li.append(pick);
    els.userList.append(li);
  }
  els.userList.hidden = !users.length;
}

function showWelcome({ switching }) {
  els.app.hidden = true;
  els.userChip.hidden = true;
  els.welcome.hidden = false;
  const known = users.length > 0;
  els.welcomeTitle.textContent = known ? "Who's using Forkcast?" : "Hi, I'm Forkcast.";
  els.welcomeLede.hidden = known;
  els.nameLabel.textContent = known ? "Someone new? What should I call you?" : "What should I call you?";
  els.nameCancel.hidden = !(switching && user);
  els.nameInput.value = "";
  setNameError(null);
  renderUserList();
  (els.userList.querySelector("button") || els.nameInput).focus();
}

function showApp() {
  els.welcome.hidden = true;
  els.app.hidden = false;
  els.userChip.hidden = false;
  els.userName.textContent = user.name;
  els.userInitial.textContent = user.name.charAt(0).toUpperCase();
  els.userChip.title = `${user.name}: switch user`;
  refreshAll();
  pollNudges();
}

function setNameError(message) {
  els.nameError.textContent = message || "";
  els.nameError.hidden = !message;
  els.nameInput.setAttribute("aria-invalid", String(Boolean(message)));
}

function resetForUser() {
  seenNudges.clear();
  els.toasts.replaceChildren();
  els.transcript.replaceChildren();
  waterGoal = null;
}

function selectUser(next) {
  if (session.active) stop();
  const changed = !user || user.id !== next.id;
  user = next;
  users = rememberUser(users, next);
  saveUsers();
  if (changed) resetForUser();
  hideBanner();
  showApp();
}

async function onNameSubmit(e) {
  e.preventDefault();
  const name = cleanName(els.nameInput.value);
  if (!name) { setNameError("Type a name to continue."); els.nameInput.focus(); return; }
  setNameError(null);
  els.nameSubmit.disabled = true;
  els.nameSubmit.textContent = "Adding…";
  const result = await registerUser(name);
  els.nameSubmit.disabled = false;
  els.nameSubmit.textContent = "Continue";
  if (result.error) { setNameError(result.error); els.nameInput.focus(); return; }
  selectUser(result.user);
}

// After "Delete my data" the server has forgotten this user, so this device does too.
function forgetCurrentUser() {
  users = dropUser(users, user.id);
  user = null;
  saveUsers();
  resetForUser();
  showWelcome({ switching: false });
}

// ---------- wire up ----------
els.start.addEventListener("click", start);
els.stop.addEventListener("click", stop);
els.camera.addEventListener("click", () => (session.cameraOn ? cameraOff() : cameraOn()));
els.say.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = els.sayText.value.trim();
  if (!text || !socketOpen()) return;
  addLine("user", text);
  send({ type: "text", text });
  els.sayText.value = "";
});
els.addGlass.addEventListener("click", addGlass);
els.deleteData.addEventListener("click", askDeleteData);
els.confirmDelete.addEventListener("close", () => {
  if (els.confirmDelete.returnValue === "delete") deleteData();
});
els.nameForm.addEventListener("submit", onNameSubmit);
els.nameInput.addEventListener("input", () => setNameError(null));
els.nameCancel.addEventListener("click", () => { if (user) showApp(); });
els.userChip.addEventListener("click", () => showWelcome({ switching: true }));
document.addEventListener("visibilitychange", () => { if (!document.hidden) pollNudges(); });

setStatus("idle");
if (user) showApp(); else showWelcome({ switching: false });
setInterval(() => { refreshToday(); pollNudges(); }, POLL_MS);
