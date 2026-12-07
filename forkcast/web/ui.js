// Small pure helpers used by app.js (kept DOM-free so they can be unit-tested with node).

// ---------- numbers ----------
const fmt = (n) => Math.round(Number(n) || 0).toLocaleString("en-US");

// A calorie range as the Today panel prints it: "1,240–1,610", or one number when flat.
export function kcalText(low, high) {
  return low === high ? fmt(low) : `${fmt(low)}–${fmt(high)}`;
}

// Mic meter width in percent. The square root makes quiet speech visible.
export function levelPercent(level) {
  return Math.min(100, Math.round(Math.sqrt(Math.max(0, level)) * 100));
}

// ---------- users ----------
// The server issues user ids (POST /api/users); the client never derives one from a name.
// An id is a bearer id: it only travels in headers and the socket's hello message.
export const USER_ID_RE = /^u-[0-9a-f]{24}$/;
const NAME_MAX = 40;
const MAX_SAVED_USERS = 12;

// The name as typed, tidied for the server and the header chip; null when empty.
export function cleanName(raw) {
  const name = String(raw ?? "").trim().replace(/\s+/g, " ").slice(0, NAME_MAX).trim();
  return name || null;
}

// { id, name } when this is a user the server issued, else null.
export function validUser(u) {
  if (u && typeof u.id === "string" && USER_ID_RE.test(u.id) && typeof u.name === "string" && u.name.trim()) {
    return { id: u.id, name: u.name };
  }
  return null;
}

function parseJson(json) {
  try { return JSON.parse(json); } catch { return null; }
}

// What localStorage "forkcast.user" holds, if it is still usable.
export function parseStoredUser(json) {
  return validUser(parseJson(json));
}

// What localStorage "forkcast.users" holds: the users saved on this device.
export function parseStoredUsers(json) {
  const list = parseJson(json);
  if (!Array.isArray(list)) return [];
  const seen = new Set();
  const users = [];
  for (const item of list) {
    const u = validUser(item);
    if (u && !seen.has(u.id)) { seen.add(u.id); users.push(u); }
  }
  return users;
}

// The saved list with this user first (most recent first), each user once.
export function rememberUser(list, user) {
  return [user, ...list.filter((u) => u.id !== user.id)].slice(0, MAX_SAVED_USERS);
}

export function dropUser(list, id) {
  return list.filter((u) => u.id !== id);
}

export const TOKEN_HELP = "This Forkcast needs its access link. Open the link you were given (it ends in ?token=…).";

// Inline message when POST /api/users fails; status is null when the server was unreachable.
export function registerError(status) {
  if (!status) return "Couldn't reach the Forkcast server. Check it's running, then try again.";
  if (status === 404 || status === 405) return "This Forkcast server can't add people yet. Update the server, then try again.";
  if (status === 401 || status === 403) return TOKEN_HELP;
  if (status === 400 || status === 422) return "The server didn't accept that name. Try a shorter one.";
  return `Couldn't add you just now (error ${status}). Try again.`;
}

// ---------- URLs and auth ----------
// Take ?token= out of the page URL: { token, url } where url is the address to show instead.
export function takeToken(href) {
  const u = new URL(href);
  if (!u.searchParams.has("token")) return { token: null, url: null };
  const token = u.searchParams.get("token") || null;
  u.searchParams.delete("token");
  return { token, url: u.toString() };
}

// REST headers. Secrets go in headers, never in URLs (those end up in access logs).
export function apiHeaders({ user = null, token = null, json = false }) {
  const h = {};
  if (user) h["X-Forkcast-User"] = user;
  if (token) h["X-Forkcast-Token"] = token;
  if (json) h["Content-Type"] = "application/json";
  return h;
}

export function wsUrl(loc) {
  return `${loc.protocol === "https:" ? "wss" : "ws"}://${loc.host}/ws/live`;
}

// The first message on every live socket, before any audio, image or text.
export function helloMessage({ user, token = null, resume = false }) {
  return { type: "hello", user, token: token || null, resume: Boolean(resume) };
}

// ---------- live session ----------
export const MAX_RECONNECTS = 3;
const POLICY_CLOSE = 1008;   // missing or wrong user or token: retrying will not help
const ERROR_CLOSE = 1011;    // the model failed (bad key, quota, unknown model): retrying will not help
const LIMIT_CLOSE = 4001;    // the session reached its time or cost cap: start a new one, don't retry

export function reconnectDelay(attempt) {
  return attempt >= 1 && attempt <= MAX_RECONNECTS ? 1000 * 2 ** (attempt - 1) : null;
}

// What to do when the live socket closes. attempt is the reconnect try in progress (0 when none):
// { action: "retry", attempt, delay } | "refused" | "failed" | "limit" | "gave_up" | "unreachable" | "ended".
// Only a session that went live and closed for some other reason (a drop, or the model's
// connection ending normally) is retried, at most MAX_RECONNECTS times.
export function closeAction({ code, attempt, everLive, userStopped = false, opened = true }) {
  if (code === POLICY_CLOSE) return { action: "refused" };
  if (code === ERROR_CLOSE) return { action: "failed" };
  if (code === LIMIT_CLOSE) return { action: "limit" };
  if (!userStopped && everLive) {
    const delay = reconnectDelay(attempt + 1);
    return delay == null ? { action: "gave_up" } : { action: "retry", attempt: attempt + 1, delay };
  }
  if (!opened && !everLive) return { action: "unreachable" };
  return { action: "ended" };
}

// After a limit close Forkcast has just said goodbye, and most of that audio is still queued in
// the player (it arrives faster than it plays), so it plays out before the session ends. Any
// other close drops what is queued.
export function playsOutOnClose(action) {
  return action === "limit";
}

// Real output from the model: its voice or its words. "ready" doesn't count, because the
// server sends it before the model connection is up.
function isModelOutput(msg) {
  return msg?.type === "audio" || (msg?.type === "transcript" && msg.role === "agent");
}

// The reconnect try count after a server message: back to 0 once the model is heard again.
export function attemptAfter(msg, attempt) {
  return isModelOutput(msg) ? 0 : attempt;
}

const STATUS = { idle: "Ready", connecting: "Connecting…", live: "Live", error: "Error" };
export function statusText(state, attempt) {
  if (state === "reconnecting") return `Reconnecting ${attempt} of ${MAX_RECONNECTS}…`;
  return STATUS[state] ?? state;
}

// What the stage says when the server reports the live session is ready.
export function readyText(msg, localName) {
  if (msg.resumed) return "Reconnected. Forkcast starts a fresh conversation but still knows your notes and today's log.";
  const name = msg.name || localName;
  return name ? `Forkcast is saying hi to ${name}` : "Forkcast is saying hi";
}

// Drop a socket's handlers so its late close/error events can't touch a newer session.
export function detachSocket(ws) {
  ws.onopen = ws.onclose = ws.onerror = ws.onmessage = null;
  return ws;
}

// ---------- audio ----------
// Loudest sample in a chunk of 16-bit PCM, from 0 (silence) to 1 (full scale).
export function peakLevel(buffer) {
  const samples = new Int16Array(buffer);
  let peak = 0;
  for (let i = 0; i < samples.length; i++) {
    const v = Math.abs(samples[i]);
    if (v > peak) peak = v;
  }
  return Math.min(1, peak / 32768);
}

// A real mic in a quiet room still picks up some noise; a muted, idle or virtual
// input device sends (almost) exact zeros.
const SILENT_MIC_PEAK = 0.002;
export function isSilentMic(maxLevel) {
  return maxLevel < SILENT_MIC_PEAK;
}

// ---------- tool activity ----------
function listFoods(names) {
  if (names.length <= 1) return names.join("");
  if (names.length <= 3) return `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
  return `${names.slice(0, 3).join(", ")} and ${names.length - 3} more`;
}

function plateFoods(args) {
  const items = Array.isArray(args?.items) ? args.items : [];
  return items.map((i) => (typeof i?.food === "string" ? i.food.trim() : "")).filter(Boolean);
}

// The chip shown while a tool runs; null for tools the user need not see.
export function activityLabel(name, args) {
  switch (name) {
    case "lookup_nutrition": {
      const foods = plateFoods(args);
      return `Looking up ${foods.length ? listFoods(foods) : "food"}…`;
    }
    case "log_meal": return `Logging ${args?.label || "the meal"}…`;
    case "update_meal": return "Updating the meal…";
    case "log_water": return Number(args?.ml) > 0 ? `Logging ${Math.round(args.ml)} ml of water…` : "Logging water…";
    case "get_today_summary": return "Checking today…";
    case "remember": return "Noting that down…";
    case "forget": return "Forgetting that…";
    case "update_profile": return "Updating your profile…";
    default: return null;
  }
}

const DONE = {
  update_meal: "Meal updated", log_water: "Water logged", remember: "Remembered",
  forget: "Forgotten", update_profile: "Profile updated",
};

// The chip shown when a tool returns; null on errors and for read-only tools.
export function toolDoneLabel(name, response) {
  if (!response || response.error || response.logged === false || response.updated === false
      || response.deleted === false) return null;
  if (name === "log_meal") {
    if (response.duplicate) return "Already logged";
    return response.kcal_low != null ? `Logged ${kcalText(response.kcal_low, response.kcal_high)} kcal` : "Meal logged";
  }
  return DONE[name] ?? null;
}

const TODAY_TOOLS = new Set(["log_meal", "update_meal", "log_water", "remember", "forget", "update_profile"]);
export function refreshesToday(name) {
  return TODAY_TOOLS.has(name);
}

// ---------- Today panel ----------
// What the Today panel shows for one meal.
export function mealView(m, formatTime) {
  return {
    label: m.label,
    time: formatTime(m.eaten_at),
    kcal: `${kcalText(m.kcal_low, m.kcal_high)} kcal`,
    items: (m.items || []).map((i) => `${i.food} ${Math.round(i.grams)} g`).join(", "),
    estimate: m.confidence === "low",
  };
}

export const GLASS_ML = 250;
const DEFAULT_WATER_GOAL_ML = 2000;

export function waterView(waterMl, goalMl) {
  const ml = Math.max(0, Number(waterMl) || 0);
  const goal = Number(goalMl) > 0 ? Number(goalMl) : DEFAULT_WATER_GOAL_ML;
  const text = `${fmt(ml)} of ${fmt(goal)} ml`;
  return {
    pct: Math.min(100, Math.round((ml / goal) * 100)),
    text,
    glasses: Math.floor(ml / GLASS_ML),
    label: `Water: ${text}`,
  };
}

// Profile fields worth showing under "What Forkcast remembers".
export function profileFacts(p) {
  if (!p) return [];
  const facts = [];
  if (p.diet) facts.push(["Diet", p.diet]);
  if (p.allergies) facts.push(["Allergies", p.allergies]);
  if (p.wake_time && p.sleep_time) facts.push(["Day", `${p.wake_time} to ${p.sleep_time}`]);
  return facts;
}

// ---------- nudges ----------
const NUDGE_TITLES = {
  water: "Water", water_pace: "Water",
  meal_gap: "Time to eat?",
  after_meal: "How was that meal?", check_in: "How was that meal?", checkin: "How was that meal?",
};
const ACTION_LABELS = {
  log_water: "Log a glass", log_meal: "Tell Forkcast", not_now: "Not now", dismiss: "Not now", later: "Not now",
  talk: "Talk", ok: "OK",
};

export function actionLabel(action) {
  if (ACTION_LABELS[action]) return ACTION_LABELS[action];
  const words = String(action).replace(/[_-]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function nudgeView(n) {
  return {
    id: n.id,
    title: NUDGE_TITLES[n.kind] ?? "From Forkcast",
    text: n.text,
    actions: (n.actions || []).map((action) => ({ action, label: actionLabel(action) })),
  };
}

// What the app does after a nudge reply is sent. "Tell Forkcast" on a meal-gap nudge opens the
// conversation: "start" a voice session, or "focus" the text box when one is already going.
export function nudgeFollowUp(action, live) {
  if (action !== "log_meal") return null;
  return live ? "focus" : "start";
}

export function unseenNudges(nudges, seen) {
  return (nudges || []).filter((n) => !seen.has(n.id));
}
