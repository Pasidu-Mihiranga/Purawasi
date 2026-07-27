const BASE = import.meta.env.VITE_API_BASE ?? "/api";
import { keycloakAccessToken } from "./keycloak";

function headers(): HeadersInit {
  const uid = localStorage.getItem("purawasi_user_id");
  const token = keycloakAccessToken() ?? localStorage.getItem("purawasi_token");
  return {
    "Content-Type": "application/json",
    ...(uid ? { "X-User-Id": uid } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

// Identity-only headers (no Content-Type) for multipart/FormData requests.
function authHeaders(): HeadersInit {
  const uid = localStorage.getItem("purawasi_user_id");
  const token = keycloakAccessToken() ?? localStorage.getItem("purawasi_token");
  return {
    ...(uid ? { "X-User-Id": uid } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

/** Whisper STT — auto-detect spoken language; UI lang is sent as a hint only. */
export function sttLanguage(_uiLang: string): string {
  return "auto";
}

/** UI language hint for domain prompts (si/ta/en). */
export function sttUiHint(uiLang: string): string {
  if (uiLang === "si" || uiLang === "ta" || uiLang === "en") return uiLang;
  return "en";
}

export interface SttResult {
  text: string;
  normalized_transcript?: string;
  detected_language?: string;
  quality_score?: number;
  needs_confirmation?: boolean;
  rejected_reason?: string | null;
  engine?: string;
}

/** Strip markdown/URLs so Sinhala TTS reads naturally. */
export function textForSpeech(content: string): string {
  return content
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/[*_#>`|]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** Pick TTS language from answer script. */
export function detectAnswerLanguage(text: string, fallback: string): string {
  if (/[\u0D80-\u0DFF]/.test(text)) return "si";
  if (/[\u0B80-\u0BFF]/.test(text)) return "ta";
  if (fallback === "si" || fallback === "ta" || fallback === "en") return fallback;
  return "en";
}

/**
 * Stream a fast-path voice answer (text in → tokens out) via the voice fast path
 * (`/voice/ask` → `achat_stream_fast`). This bypasses the heavy multi-agent
 * `/chat` graph (guardrail + router + verification + memory distillation) for a
 * sub-2s latency budget, while keeping RAG grounding. The turn is persisted into
 * the caller's active session, so voice history stays in the same chat thread.
 */
export async function askVoice(
  text: string,
  language: string,
  onToken: (t: string) => void,
  onDone: (full: string) => void,
  opts?: { onMeta?: (m: { session_id?: string }) => void },
) {
  let full = "";
  const res = await fetch(`${BASE}/voice/ask`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({
      text,
      language,
      user_id: localStorage.getItem("purawasi_user_id"),
      session_id: localStorage.getItem("purawasi_session_id"),
    }),
  });
  if (!res.ok || !res.body) {
    onDone(full);
    return;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop() ?? "";
    for (const evt of events) {
      const line = evt.split("\n").find((l) => l.startsWith("data:"));
      if (!line) continue;
      try {
        const d = JSON.parse(line.slice(5).trim());
        if (d.type === "token") {
          full += d.content;
          onToken(d.content);
        } else if (d.type === "meta" && d.session_id) {
          // Keep the voice turn in the same visible chat thread.
          localStorage.setItem("purawasi_session_id", d.session_id);
          opts?.onMeta?.({ session_id: d.session_id });
        }
      } catch {
        /* ignore */
      }
    }
  }
  onDone(full);
}

const LANG_TAGS: Record<string, string> = { en: "en-US", si: "si-LK", ta: "ta-LK" };

let activeAudio: HTMLAudioElement | null = null;

/** Speak and resolve when playback finishes (needed for continuous voice loop). */
export function speak(text: string, language: string): Promise<void> {
  return new Promise((resolve) => {
    if (!text.trim()) {
      resolve();
      return;
    }
    stopSpeaking();

    const finish = () => resolve();

    if (language === "si" || language === "ta") {
      const spoken = textForSpeech(text).slice(0, 2000);
      if (!spoken) {
        finish();
        return;
      }
      const form = new FormData();
      form.append("text", spoken);
      form.append("language", language);
      fetch(`${BASE}/voice/tts`, {
        method: "POST",
        headers: authHeaders(),
        body: form,
      })
        .then(async (res) => {
          if (!res.ok) throw new Error("tts failed");
          const blob = await res.blob();
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          activeAudio = audio;
          audio.onended = () => {
            URL.revokeObjectURL(url);
            finish();
          };
          audio.onerror = () => {
            URL.revokeObjectURL(url);
            finish();
          };
          await audio.play();
        })
        .catch(() => {
          browserSpeak(spoken, language, finish);
        });
      return;
    }
    browserSpeak(text, language, finish);
  });
}

function browserSpeak(text: string, language: string, onEnd: () => void) {
  if (!("speechSynthesis" in window)) {
    onEnd();
    return;
  }
  const u = new SpeechSynthesisUtterance(text);
  u.lang = LANG_TAGS[language] ?? "en-US";
  u.onend = onEnd;
  u.onerror = onEnd;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(u);
}

export function stopSpeaking() {
  if (activeAudio) {
    activeAudio.pause();
    activeAudio.onended = null;
    activeAudio = null;
  }
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}

export interface SpeechQueue {
  /** Feed streamed answer text; complete sentences are spoken as they arrive. */
  push: (chunk: string) => void;
  /** Speak any remaining buffered text and resolve when playback finishes. */
  flush: () => Promise<void>;
  /** Abort: drop the queue and stop current playback. */
  cancel: () => void;
}

// Speak a streamed answer sentence-by-sentence so the first audio plays as soon
// as the first sentence is ready — instead of waiting for the whole answer to be
// generated and synthesized. Sentences are played sequentially (each `speak`
// awaits the previous) because `speak` cancels any current playback on start.
export function createSpeechQueue(
  language: string,
  opts: { onStart?: () => void; minChars?: number } = {},
): SpeechQueue {
  const minChars =
    opts.minChars ??
    (language === "si" || language === "ta" ? 14 : 24);
  const queue: string[] = [];
  let buffer = "";
  let draining = false;
  let cancelled = false;
  let started = false;
  let drainDone: Promise<void> = Promise.resolve();

  const flushSentences = (final: boolean) => {
    // Latin + Sinhala danda (。) + Tamil danda + newlines
    const parts = buffer.split(/(?<=[.!?。।…\u0DF4])\s+|\n+/);
    buffer = final ? "" : (parts.pop() ?? "");
    for (const p of parts) {
      const s = textForSpeech(p);
      if (s) queue.push(s);
    }
    if (final) {
      const tail = textForSpeech(buffer);
      if (tail) queue.push(tail);
      buffer = "";
    }
  };

  const drain = () => {
    if (draining) return drainDone;
    draining = true;
    drainDone = (async () => {
      while (!cancelled && queue.length) {
        const sentence = queue.shift()!;
        if (!started) {
          started = true;
          opts.onStart?.();
        }
        const lang = detectAnswerLanguage(sentence, language);
        await speak(sentence, lang);
      }
      draining = false;
    })();
    return drainDone;
  };

  return {
    push(chunk: string) {
      if (cancelled) return;
      buffer += chunk;
      // Only emit once we have at least one terminator and enough text to be
      // worth a TTS round-trip (avoids many tiny si/ta synthesis calls).
      if (/[.!?。।…\u0DF4\n]/.test(buffer) && buffer.trim().length >= minChars) {
        flushSentences(false);
        void drain();
      }
    },
    async flush() {
      if (cancelled) return;
      flushSentences(true);
      await drain();
    },
    cancel() {
      cancelled = true;
      queue.length = 0;
      buffer = "";
      stopSpeaking();
    },
  };
}

export interface VoiceRecorder {
  stop: () => void;
}

/**
 * Record until silence (EOU). When the speaker pauses, audio is sent to Whisper
 * STT — works for Sinhala, Tamil, English, and auto-detect.
 */
export async function recordUntilSilence(
  language: string,
  opts: {
    onStart?: () => void;
    onSpeechEnd?: () => void;
    onVoiceActivity?: (speaking: boolean) => void;
    onResult: (result: SttResult) => void;
    onError?: (e: unknown) => void;
    silenceMs?: number;
    maxMs?: number;
  },
): Promise<VoiceRecorder> {
  const silenceMs =
    opts.silenceMs ??
    (language === "si" || language === "ta" ? 1100 : 900);
  const maxMs = opts.maxMs ?? 45000;
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
        channelCount: 1,
        sampleRate: 48000,
      },
    });
  } catch (e) {
    opts.onError?.(e);
    return { stop: () => {} };
  }

  const ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
  if (ctx.state === "suspended") {
    try {
      await ctx.resume();
    } catch {
      /* browser may block until gesture — mic click already counts */
    }
  }
  const source = ctx.createMediaStreamSource(stream);
  const analyser = ctx.createAnalyser();
  analyser.fftSize = 512;
  source.connect(analyser);
  const buf = new Uint8Array(analyser.frequencyBinCount);

  const mime =
    MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";
  const recorder = new MediaRecorder(stream, { mimeType: mime });
  const parts: Blob[] = [];
  recorder.ondataavailable = (e) => e.data.size > 0 && parts.push(e.data);

  let stopped = false;
  let resultSent = false;
  let lastVoiceAt = performance.now();
  let spoke = false;
  let wasSpeaking = false;
  const startedAt = performance.now();

  const cleanup = () => {
    stopped = true;
    opts.onVoiceActivity?.(false);
    try {
      ctx.close();
    } catch {
      /* noop */
    }
    stream.getTracks().forEach((t) => t.stop());
  };

  recorder.onstop = async () => {
    if (resultSent) return;
    resultSent = true;
    opts.onSpeechEnd?.();
    const blob = new Blob(parts, { type: recorder.mimeType || "audio/webm" });
    if (!spoke || blob.size < 400) {
      opts.onResult({ text: "", needs_confirmation: true, rejected_reason: "audio_too_short" });
      return;
    }
    try {
      if (!localStorage.getItem("purawasi_user_id")) {
        const { createGuest } = await import("@/lib/api");
        await createGuest().catch(() => {});
      }
      const form = new FormData();
      form.append("audio", blob, "speech.webm");
      form.append("language", sttLanguage(language));
      form.append("ui_language", sttUiHint(language));
      const res = await fetch(`${BASE}/voice/stt`, {
        method: "POST",
        headers: authHeaders(),
        body: form,
      });
      if (!res.ok) {
        let detail = `Speech recognition failed (${res.status})`;
        try {
          const err = await res.json();
          detail = typeof err.detail === "string" ? err.detail : detail;
        } catch {
          /* ignore */
        }
        opts.onError?.(new Error(detail));
        opts.onResult({ text: "", needs_confirmation: true, rejected_reason: "stt_failed" });
        return;
      }
      const data = await res.json();
      opts.onResult({
        text: (data?.text ?? "").trim(),
        normalized_transcript: data?.normalized_transcript,
        detected_language: data?.detected_language,
        quality_score: data?.quality_score,
        needs_confirmation: data?.needs_confirmation,
        rejected_reason: data?.rejected_reason,
        engine: data?.engine,
      });
    } catch (e) {
      opts.onError?.(e);
    }
  };

  const tick = () => {
    if (stopped) return;
    analyser.getByteTimeDomainData(buf);
    let sum = 0;
    for (let i = 0; i < buf.length; i++) {
      const v = (buf[i] - 128) / 128;
      sum += v * v;
    }
    const rms = Math.sqrt(sum / buf.length);
    const now = performance.now();
    const speaking = rms > 0.028;
    if (speaking !== wasSpeaking) {
      wasSpeaking = speaking;
      opts.onVoiceActivity?.(speaking);
    }
    if (speaking) {
      spoke = true;
      lastVoiceAt = now;
    }
    const silent = spoke && now - lastVoiceAt > silenceMs;
    const tooLong = now - startedAt > maxMs;
    if (silent || tooLong) {
      cleanup();
      if (recorder.state !== "inactive") recorder.stop();
      return;
    }
    requestAnimationFrame(tick);
  };

  recorder.start(250);
  opts.onStart?.();
  requestAnimationFrame(tick);

  return {
    stop: () => {
      if (stopped) return;
      cleanup();
      if (recorder.state !== "inactive") recorder.stop();
    },
  };
}
