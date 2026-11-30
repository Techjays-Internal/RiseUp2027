"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  coverageApi,
  RoleplayMessage,
  RoleplayTurn,
  RoleplayDebrief,
  RoleplayScenario,
} from "../../../../lib/api";
import { useAuth } from "../../../../lib/auth";
import { useVoiceRoleplay } from "../../../../lib/useVoiceRoleplay";
import s from "./roleplay.module.css";

const SCENARIO: RoleplayScenario = {
  product: "Crystal Detergent 1kg",
  persona_name: "Mr. Gupta",
  persona_role: "kirana (small grocery) shop owner",
  competitor: "Surf",
  scheme: "Buy 10 get 1 free",
  language: "Hindi",
};

const BEAT_LABELS: Record<string, string> = {
  greet: "Greeted",
  scheme: "Named scheme",
  margin: "Margin rebuttal",
  shelf: "Shelf pitch",
  close: "Asked order",
};
const BEAT_ORDER = ["greet", "scheme", "margin", "shelf", "close"];
const MOOD_FILL: Record<string, number> = { skeptical: 1, warming: 3, convinced: 5 };
const MOOD_COLOR: Record<string, string> = {
  skeptical: "var(--skeptical)",
  warming: "var(--warming)",
  convinced: "var(--convinced)",
};

const OPENING: RoleplayTurn = {
  say: "हाँ बोलो, जल्दी — ग्राहक खड़े हैं।",
  say_en: "Yes, speak up — customers are waiting.",
  mood: "skeptical",
  canvas: "pack",
  beats_hit: [],
  coach_hint: "फ्री केस से शुरू करो — दाम नहीं, फायदा बेचो।",
  done: false,
  used_fallback: false,
};

export default function ClassroomPage() {
  const { soId } = useParams<{ soId: string }>();
  const router = useRouter();
  const { identity } = useAuth();

  const [turn, setTurn] = useState<RoleplayTurn>(OPENING);
  const [history, setHistory] = useState<RoleplayMessage[]>([]);
  const [beats, setBeats] = useState<Set<string>>(new Set());
  const [canvasView, setCanvasView] = useState<string>("pack");
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [debrief, setDebrief] = useState<RoleplayDebrief | null>(null);
  const [blink, setBlink] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [listening, setListening] = useState(false);
  const guyRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!identity) router.replace("/");
  }, [identity, router]);

  // idle blink
  useEffect(() => {
    const id = setInterval(() => {
      if (Math.random() > 0.35) {
        setBlink(true);
        setTimeout(() => setBlink(false), 130);
      }
    }, 2600);
    return () => clearInterval(id);
  }, []);

  // make him "speak" briefly whenever his line changes
  useEffect(() => {
    setSpeaking(true);
    const id = setTimeout(() => setSpeaking(false), 1500);
    return () => clearTimeout(id);
  }, [turn]);

  // 2.5D parallax
  const onMove = (e: React.PointerEvent) => {
    const el = guyRef.current;
    if (!el) return;
    const r = e.currentTarget.getBoundingClientRect();
    const dx = (e.clientX - (r.left + r.width / 2)) / r.width;
    const dy = (e.clientY - (r.top + r.height / 2)) / r.height;
    el.style.transform = `rotateY(${dx * 10}deg) rotateX(${-dy * 9}deg)`;
  };
  const onLeave = () => {
    if (guyRef.current) guyRef.current.style.transform = "";
  };

  const send = useCallback(
    async (text: string) => {
      const line = text.trim();
      if (!line || loading || !identity || debrief) return;
      const nextHistory = [...history, { role: "user" as const, content: line }];
      setHistory(nextHistory);
      setInput("");
      setLoading(true);
      try {
        const res = await coverageApi.roleplayTurn(
          { rep_message: line, history, scenario: SCENARIO },
          identity.userId
        );
        setTurn(res);
        setBeats((prev) => new Set([...prev, ...res.beats_hit]));
        if (res.canvas && res.canvas !== "none") setCanvasView(res.canvas);
        setHistory([...nextHistory, { role: "assistant", content: res.say }]);
        if (res.done) {
          const d = await coverageApi.roleplayDebrief(
            { history: [...nextHistory, { role: "assistant", content: res.say }], scenario: SCENARIO },
            identity.userId
          );
          setDebrief(d);
        }
      } catch {
        setTurn({
          ...turn,
          say: "(network issue — ek minute, phir try karo)",
          say_en: "(network issue — try again in a moment)",
        });
      } finally {
        setLoading(false);
      }
    },
    [history, identity, loading, debrief, turn]
  );

  const startListening = () => {
    /* Browser speech-to-text (free, on-device). Non-standard API, so typed as
       any. Phase 3 replaces this with Gemini Live native audio over the agent
       service. */
    const w = window as unknown as Record<string, unknown>;
    type SREvent = { results: ArrayLike<ArrayLike<{ transcript: string }>> };
    type SRInstance = {
      lang: string;
      interimResults: boolean;
      onresult: (e: SREvent) => void;
      onend: () => void;
      onerror: () => void;
      start: () => void;
    };
    const SR = (w.webkitSpeechRecognition || w.SpeechRecognition) as (new () => SRInstance) | undefined;
    if (!SR) {
      alert("Voice input isn't supported in this browser — type your pitch instead. (Real voice uses Gemini Live.)");
      return;
    }
    const rec = new SR();
    rec.lang = "hi-IN";
    rec.interimResults = false;
    setListening(true);
    rec.onresult = (e) => {
      const text = e.results[0][0].transcript;
      setInput((prev) => (prev ? prev + " " : "") + text);
    };
    rec.onend = () => setListening(false);
    rec.onerror = () => setListening(false);
    rec.start();
  };

  // keep a ref of beats so the voice onDone callback can read the latest set
  const beatsRef = useRef<Set<string>>(new Set());
  useEffect(() => {
    beatsRef.current = beats;
  }, [beats]);

  // --- Gemini Live voice mode (optional; talks to the voice-agent service) ---
  const voice = useVoiceRoleplay(`rp-${soId}`, {
    onCaption: (t) => setTurn((p) => ({ ...p, say: t, say_en: "", used_fallback: false })),
    onCanvas: (v) => setCanvasView(v),
    onMood: (m) => setTurn((p) => ({ ...p, mood: m as RoleplayTurn["mood"] })),
    onBeat: (b) => setBeats((prev) => new Set([...prev, b])),
    onDone: () => {
      const hit = beatsRef.current;
      setDebrief({
        passed: hit.has("close"),
        beats: Object.fromEntries(BEAT_ORDER.map((b) => [b, hit.has(b)])),
        verdict: hit.has("close") ? "Drill complete — order secured." : "Not closed yet.",
        improve: "Practise the margin rebuttal without hints next time.",
        used_fallback: false,
      });
    },
    onError: (msg) => setTurn((p) => ({ ...p, coach_hint: msg })),
  });

  const restart = () => {
    voice.disconnect();
    setTurn(OPENING);
    setHistory([]);
    setBeats(new Set());
    setCanvasView("pack");
    setDebrief(null);
    setInput("");
  };

  if (!identity) return null;
  const isSelf = identity.role === "so" && identity.userId === soId;

  return (
    <>
      <header className="page-header">
        <span className="eyebrow">Practice · Roleplay drill</span>
        <h1>Sell Crystal to Mr. Gupta</h1>
        <p className="subtitle">
          {isSelf ? "Your drill" : "Preview"} — practise the real counter conversation. Type your
          pitch (or tap the mic). He only agrees if you handle the objections.
        </p>
      </header>

      <div className={s.stage} aria-live="polite">
        <div className={s.hud}>
          <span className={s.goal}>🎯 <b>Get a Crystal order</b> using the new scheme</span>
          <span className={s.live}>{turn.used_fallback ? "DEMO" : "LIVE · Gemini"}</span>
        </div>

        {!debrief ? (
          <>
            <div className={s.body}>
              {/* SCENE */}
              <div className={s.scene} onPointerMove={onMove} onPointerLeave={onLeave}>
                <div className={s.plate}>
                  <span className={s.nm}>श्री गुप्ता · Mr. Gupta</span>
                  <span className={s.role}>Kirana owner</span>
                  <span className={s.meter} aria-hidden="true">
                    {[0, 1, 2, 3, 4].map((i) => (
                      <span
                        key={i}
                        className={s.pip}
                        style={i < MOOD_FILL[turn.mood] ? { background: MOOD_COLOR[turn.mood] } : undefined}
                      />
                    ))}
                  </span>
                </div>

                <div className={s.guyWrap}>
                  <div
                    ref={guyRef}
                    className={[s.guy, s[turn.mood], blink ? s.blink : "", speaking ? s.speaking : ""]
                      .filter(Boolean)
                      .join(" ")}
                  >
                    <svg viewBox="0 0 240 250" role="img" aria-label="Mr. Gupta">
                      <path d="M55 250 Q60 188 95 172 L145 172 Q180 188 185 250 Z" fill="#b9833f" />
                      <path d="M104 150 Q120 170 136 150 L136 176 Q120 186 104 176 Z" fill="#c08a52" />
                      <g>
                        <ellipse cx="66" cy="104" rx="10" ry="15" fill="#c08a52" />
                        <ellipse cx="174" cy="104" rx="10" ry="15" fill="#c08a52" />
                        <path d="M70 70 Q70 38 120 38 Q170 38 170 70 L170 108 Q170 150 120 158 Q70 150 70 108 Z" fill="#c9915a" />
                        <path d="M70 72 Q68 40 120 36 Q172 40 170 72 Q150 54 120 54 Q90 54 70 72 Z" fill="#2b2420" />
                        <g stroke="#3a322b" strokeWidth="2.5" fill="none">
                          <circle cx="97" cy="98" r="16" fill="#ffffff" fillOpacity="0.14" />
                          <circle cx="143" cy="98" r="16" fill="#ffffff" fillOpacity="0.14" />
                          <path d="M113 96 Q120 92 127 96" />
                          <path d="M81 96 L70 94" />
                          <path d="M159 96 L170 94" />
                        </g>
                        <g fill="#2b2420">
                          <rect className={`${s.brow} ${s.browL}`} x="83" y="80" width="28" height="6" rx="3" />
                          <rect className={`${s.brow} ${s.browR}`} x="129" y="80" width="28" height="6" rx="3" />
                        </g>
                        <ellipse cx="97" cy="98" rx="9" ry="6.5" fill="#fff" />
                        <ellipse cx="143" cy="98" rx="9" ry="6.5" fill="#fff" />
                        <circle cx="98" cy="99" r="3.6" fill="#2b2420" />
                        <circle cx="144" cy="99" r="3.6" fill="#2b2420" />
                        <rect className={s.lid} x="86" y="88" width="22" height="13" rx="6" fill="#c9915a" />
                        <rect className={s.lid} x="132" y="88" width="22" height="13" rx="6" fill="#c9915a" />
                        <path d="M120 100 Q114 116 120 122 Q126 122 128 118" fill="none" stroke="#a87440" strokeWidth="2.5" strokeLinecap="round" />
                        <path d="M98 132 Q120 126 142 132 Q142 140 120 138 Q98 140 98 132 Z" fill="#332b25" />
                        <path className={`${s.mouth} ${s.mSkeptical}`} d="M104 146 Q120 140 136 146" fill="none" stroke="#7a3b2e" strokeWidth="3" strokeLinecap="round" />
                        <path className={`${s.mouth} ${s.mWarming}`} d="M104 144 Q120 150 136 144" fill="none" stroke="#7a3b2e" strokeWidth="3" strokeLinecap="round" />
                        <path className={`${s.mouth} ${s.mConvinced}`} d="M102 143 Q120 160 138 143 Q120 150 102 143 Z" fill="#7a3b2e" />
                        <ellipse className={s.talkMouth} cx="120" cy="147" rx="8" ry="2" fill="#5a2a20" />
                      </g>
                    </svg>
                  </div>
                </div>
                <div className={s.shadow} aria-hidden="true" />
                <div className={s.caption}>
                  <div className={s.capHi}>“{turn.say}”</div>
                  {turn.say_en && <div className={s.capEn}>“{turn.say_en}”</div>}
                </div>
              </div>

              {/* COACH CANVAS */}
              <div className={s.canvas}>
                <div className={s.canvasLbl}>Coach canvas</div>
                <div className={s.face}>
                  {canvasView === "pack" && (
                    <div>
                      <div className={s.cvTitle}>The product</div>
                      <div className={s.packBox}><div className="pn">CRYSTAL</div><div className="pband" /></div>
                    </div>
                  )}
                  {canvasView === "ladder" && (
                    <div>
                      <div className={s.cvTitle}>Your margin vs his Surf</div>
                      <div className={s.ladder}>
                        <div className={s.lad}><div className={`${s.bar} ${s.barSurf}`}>₹7</div><div>Surf</div></div>
                        <div className={s.lad}><div className={`${s.bar} ${s.barCrystal}`}>₹11</div><div>Crystal</div></div>
                      </div>
                      <div className={s.win}>₹4 more per case with the scheme ✓</div>
                    </div>
                  )}
                  {canvasView === "scheme" && (
                    <div>
                      <div className={s.cvTitle}>Buy 10, get 1 free</div>
                      <div className={s.boxes}>
                        {Array.from({ length: 10 }).map((_, i) => <span key={i} className={s.mbox} />)}
                        <span className={`${s.mbox} ${s.mfree}`} />
                      </div>
                      <div className={s.calc}>10 + <span className={s.pos}>1 free</span></div>
                      <div className={s.sub}>≈ 9.1% extra · effective margin &gt; Surf</div>
                    </div>
                  )}
                  {canvasView === "shelf" && (
                    <div>
                      <div className={s.cvTitle}>Where it sells</div>
                      <div className={s.shelf}>
                        <div className={s.srow}><span className={s.slot}>Surf</span><span className={`${s.slot} ${s.ours}`}>CRYSTAL<br />eye-level</span><span className={s.slot}>Tide</span></div>
                        <div className={s.srow}><span className={s.slot}>Rin</span><span className={s.slot}>Ghadi</span><span className={s.slot}>Wheel</span></div>
                      </div>
                    </div>
                  )}
                  {canvasView === "order" && (
                    <div>
                      <div className={s.cvTitle}>The close</div>
                      <div className={s.slip}>
                        <div className={s.slipRow}><span>Crystal 1kg</span><span>× 2 case</span></div>
                        <div className={s.slipRow}><span>Scheme</span><span>+2 free</span></div>
                        <div className={s.stamp}>गुप्ता जी ने हाँ कहा ✓</div>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* CONTROLS */}
            <div className={s.controls}>
              <div className={s.ticker}>
                {BEAT_ORDER.map((b) => (
                  <span key={b} className={`${s.beat} ${beats.has(b) ? s.beatDone : ""}`}>
                    <span className={s.tk}>{beats.has(b) ? "✓" : ""}</span>
                    {BEAT_LABELS[b]}
                  </span>
                ))}
              </div>
              <div style={{ display: "flex", gap: 10, alignItems: "center", marginBottom: 12, flexWrap: "wrap" }}>
                <button
                  type="button"
                  onClick={voice.connected ? voice.disconnect : voice.connect}
                  disabled={voice.connecting}
                  style={{
                    font: "inherit", fontWeight: 650, fontSize: "0.82rem", cursor: "pointer",
                    borderRadius: 999, padding: "8px 14px", border: "1px solid var(--line)",
                    background: voice.connected ? "var(--convinced)" : "transparent",
                    color: voice.connected ? "#06130d" : "var(--glow)",
                  }}
                >
                  {voice.connecting ? "connecting…" : voice.connected ? "● Live voice on — tap to stop" : "🎙 Voice mode (Gemini Live)"}
                </button>
                <span style={{ fontSize: "0.76rem", color: "var(--faint)" }}>
                  {voice.connected ? "Just talk — Gupta hears you." : "Real-time voice, or type below."}
                </span>
              </div>
              <div className={s.inputRow}>
                <button
                  className={`${s.mic} ${listening ? s.on : ""}`}
                  type="button"
                  onClick={startListening}
                  aria-label="Speak your pitch"
                  title="Speak (browser voice; real build uses Gemini Live)"
                >
                  <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M6 11a6 6 0 0 0 12 0M12 17v4" /></svg>
                </button>
                <textarea
                  className={s.ta}
                  placeholder="Mr. Gupta se बोलो… (type your pitch, या mic दबाओ)"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      send(input);
                    }
                  }}
                  disabled={loading}
                />
                <button className={s.send} type="button" onClick={() => send(input)} disabled={loading || !input.trim()}>
                  {loading ? "…" : "Say →"}
                </button>
              </div>
              <div className={s.hint}>
                {loading ? (
                  <span className={s.spin}><span className="spinner" /> Gupta soch raha hai…</span>
                ) : turn.coach_hint ? (
                  <>💡 <b>Coach:</b> {turn.coach_hint}</>
                ) : null}
              </div>
            </div>
          </>
        ) : (
          /* DEBRIEF */
          <div className={s.debrief}>
            <span className="eyebrow" style={{ color: "var(--glow)" }}>Drill complete</span>
            <h2 style={{ color: "var(--ink)", margin: "4px 0 14px" }}>
              {debrief.passed ? "Gupta said yes 🎉" : "Not closed yet — try again"}
            </h2>
            {BEAT_ORDER.map((b) => (
              <div key={b} className={s.rr}>
                <span className={s.rrtk} style={{ background: debrief.beats[b] ? "var(--convinced)" : "var(--skeptical)" }}>
                  {debrief.beats[b] ? "✓" : "–"}
                </span>
                {BEAT_LABELS[b]}
              </div>
            ))}
            {debrief.verdict && <p style={{ color: "var(--faint)", marginTop: 12 }}>{debrief.verdict}</p>}
            {debrief.improve && (
              <div className={s.writeback}>
                <b style={{ color: "var(--ink)" }}>Practise next:</b> {debrief.improve}
                <div style={{ marginTop: 8, color: "var(--faint)", fontSize: "0.84rem" }}>
                  {debrief.passed
                    ? "“Crystal — trained & passed ✓” would be written back to the roster agent."
                    : "Keep practising — the roster agent trusts you on Crystal once you pass."}
                </div>
              </div>
            )}
            <button className={s.again} type="button" onClick={restart}>↻ Drill again</button>
          </div>
        )}
      </div>
    </>
  );
}
