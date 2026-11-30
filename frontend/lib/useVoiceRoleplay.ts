"use client";

/**
 * Browser client for the Gemini Live voice roleplay service (voice-agent/).
 * Adapted from elevetr's useADKWebSocket + useAudioWorkletManager, trimmed to
 * the roleplay flow:
 *   - mic -> AudioWorklet (16 kHz PCM) -> binary WebSocket frames
 *   - incoming Gemini Live events -> player AudioWorklet (24 kHz) + captions
 *   - typed control messages (canvas/mood/beat/done) -> callbacks
 *
 * Real-time voice can't run on Vercel serverless, so this talks to the separate
 * voice service (NEXT_PUBLIC_VOICE_WS_URL, default ws://localhost:8787).
 */

import { useCallback, useRef, useState } from "react";

const VOICE_WS_BASE =
  process.env.NEXT_PUBLIC_VOICE_WS_URL ?? "ws://localhost:8787";

type Handlers = {
  onCaption?: (text: string) => void;
  onCanvas?: (view: string) => void;
  onMood?: (mood: string) => void;
  onBeat?: (beat: string) => void;
  onDone?: () => void;
  onError?: (msg: string) => void;
};

function b64ToInt16(b64: string): Int16Array {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Int16Array(bytes.buffer);
}

export function useVoiceRoleplay(sessionId: string, handlers: Handlers) {
  const [connected, setConnected] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const micCtxRef = useRef<AudioContext | null>(null);
  const playCtxRef = useRef<AudioContext | null>(null);
  const playNodeRef = useRef<AudioWorkletNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const hRef = useRef(handlers);
  hRef.current = handlers;

  const disconnect = useCallback(() => {
    wsRef.current?.close();
    wsRef.current = null;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    micCtxRef.current?.close().catch(() => {});
    playCtxRef.current?.close().catch(() => {});
    micCtxRef.current = null;
    playCtxRef.current = null;
    playNodeRef.current = null;
    setConnected(false);
    setConnecting(false);
  }, []);

  const connect = useCallback(async () => {
    if (wsRef.current) return;
    setConnecting(true);
    try {
      // --- playback graph (24 kHz, matches Gemini Live native-audio output) ---
      const PlayCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const playCtx = new PlayCtx({ sampleRate: 24000 });
      await playCtx.audioWorklet.addModule("/worklets/pcm-player-processor.js");
      const playNode = new AudioWorkletNode(playCtx, "pcm-player-processor");
      playNode.connect(playCtx.destination);
      playCtxRef.current = playCtx;
      playNodeRef.current = playNode;

      // --- mic capture graph (16 kHz) ---
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      streamRef.current = stream;
      const micCtx = new PlayCtx({ sampleRate: 16000 });
      await micCtx.audioWorklet.addModule("/worklets/pcm-recorder-processor.js");
      const source = micCtx.createMediaStreamSource(stream);
      const recNode = new AudioWorkletNode(micCtx, "pcm-recorder-processor");
      source.connect(recNode);
      recNode.connect(micCtx.destination); // worklet outputs silence; keeps process() alive
      micCtxRef.current = micCtx;

      // --- websocket ---
      const ws = new WebSocket(`${VOICE_WS_BASE}/ws/roleplay/${encodeURIComponent(sessionId)}?voice=Charon`);
      wsRef.current = ws;

      ws.onopen = () => {
        setConnected(true);
        setConnecting(false);
        // mic frames -> Int16 -> ws
        recNode.port.onmessage = (e: MessageEvent) => {
          if (ws.readyState !== WebSocket.OPEN) return;
          const f32 = e.data as Float32Array;
          const i16 = new Int16Array(f32.length);
          for (let i = 0; i < f32.length; i++) {
            const s = Math.max(-1, Math.min(1, f32[i]));
            i16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
          }
          ws.send(i16.buffer);
        };
      };

      ws.onmessage = (ev: MessageEvent) => {
        let msg: Record<string, unknown>;
        try {
          msg = JSON.parse(ev.data as string);
        } catch {
          return;
        }
        const type = msg.type as string | undefined;
        if (type === "canvas") return hRef.current.onCanvas?.(msg.view as string);
        if (type === "mood") return hRef.current.onMood?.(msg.mood as string);
        if (type === "beat") return hRef.current.onBeat?.(msg.beat as string);
        if (type === "done") return hRef.current.onDone?.();
        if (type === "error") return hRef.current.onError?.((msg.message as string) || "error");

        // Otherwise a raw Gemini Live event: pull audio + caption.
        const ot = (msg.outputTranscription as { text?: string } | undefined)?.text;
        if (ot) hRef.current.onCaption?.(ot);
        const parts = ((msg.content as { parts?: unknown[] } | undefined)?.parts || []) as {
          inlineData?: { mimeType?: string; data?: string };
        }[];
        for (const p of parts) {
          const mime = p.inlineData?.mimeType || "";
          if (mime.startsWith("audio/") && p.inlineData?.data && playNodeRef.current) {
            const i16 = b64ToInt16(p.inlineData.data);
            playNodeRef.current.port.postMessage(i16.buffer, [i16.buffer]);
          }
        }
      };

      ws.onclose = () => disconnect();
      ws.onerror = () => {
        hRef.current.onError?.("Voice service unavailable — is voice-agent running on :8787?");
        disconnect();
      };
    } catch (err) {
      hRef.current.onError?.(
        err instanceof DOMException && err.name === "NotAllowedError"
          ? "Mic permission denied."
          : "Couldn't start voice."
      );
      disconnect();
    }
  }, [sessionId, disconnect]);

  return { connect, disconnect, connected, connecting };
}
