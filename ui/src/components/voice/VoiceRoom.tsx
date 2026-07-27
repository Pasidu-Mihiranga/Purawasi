import { useCallback, useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/cn";
import {
  askVoice,
  createSpeechQueue,
  recordUntilSilence,
  stopSpeaking,
  type SpeechQueue,
  type VoiceRecorder,
} from "@/lib/voice";
import { VoiceBubble, VoiceState } from "./VoiceBubble";

export interface VoiceSessionProps {
  language: string;
  district?: string;
  lowBandwidth?: boolean;
  autoStart?: boolean;
  onClose: () => void;
  /**
   * One-shot mode: transcribe once, hand text to chat, then close.
   * Used by the main chat mic — same agent path as typing.
   */
  onTranscript?: (text: string) => void;
  /**
   * Continuous voice loop with TTS (deprecated standalone wrapper).
   */
  onVoiceQuery?: (text: string, onToken: (t: string) => void) => Promise<string>;
}

export function VoiceSession({
  language,
  autoStart = true,
  onClose,
  onTranscript,
  onVoiceQuery,
}: VoiceSessionProps) {
  const captureOnly = !!onTranscript;
  const ask =
    onVoiceQuery ??
    ((text: string, onToken: (t: string) => void) =>
      new Promise<string>((resolve) => {
        let full = "";
        void askVoice(
          text,
          language,
          (tok) => {
            full += tok;
            onToken(tok);
          },
          (final) => resolve(final || full),
        );
      }));

  const [state, setState] = useState<VoiceState>("idle");
  const [speakingNow, setSpeakingNow] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const runningRef = useRef(false);
  const recRef = useRef<VoiceRecorder | null>(null);
  const speechRef = useRef<SpeechQueue | null>(null);
  const handlingRef = useRef(false);
  const turnEpochRef = useRef(0);
  const supported = typeof navigator !== "undefined" && !!navigator.mediaDevices;

  const stopSession = useCallback(() => {
    turnEpochRef.current += 1;
    runningRef.current = false;
    handlingRef.current = false;
    recRef.current?.stop();
    recRef.current = null;
    speechRef.current?.cancel();
    speechRef.current = null;
    stopSpeaking();
    setState("idle");
    setSpeakingNow(false);
  }, []);

  const listenOnceRef = useRef<() => Promise<void>>(async () => {});

  listenOnceRef.current = async () => {
    if (!runningRef.current) return;
    recRef.current?.stop();
    recRef.current = null;
    setErrorMsg(null);
    setState("listening");

    recRef.current = await recordUntilSilence(language, {
      silenceMs: captureOnly
        ? language === "si" || language === "ta"
          ? 1050
          : 800
        : 600,
      onVoiceActivity: (s) => setSpeakingNow(s),
      onSpeechEnd: () => {
        if (runningRef.current) setState("thinking");
      },
      onResult: async (stt) => {
        if (!runningRef.current || handlingRef.current) return;
        const epoch = turnEpochRef.current;
        handlingRef.current = true;
        try {
          if (!stt.text.trim() || stt.needs_confirmation) {
            setErrorMsg(
              "I’m not confident I heard that correctly. Please speak a little closer to the mic and try again.",
            );
            setState("listening");
            if (runningRef.current) void listenOnceRef.current();
            return;
          }
          if (!runningRef.current || epoch !== turnEpochRef.current) return;

          if (captureOnly) {
            stopSession();
          onTranscript!(stt.text.trim());
            onClose();
            return;
          }

          setState("thinking");
          const queue = createSpeechQueue(language, {
            onStart: () => runningRef.current && setState("speaking"),
          });
          speechRef.current = queue;
          const reply = await ask(stt.text, (tok) => {
            if (!runningRef.current || epoch !== turnEpochRef.current) return;
            queue.push(tok);
          });
          if (!runningRef.current || epoch !== turnEpochRef.current) {
            queue.cancel();
            return;
          }
          await queue.flush();
          speechRef.current = null;
          if (!runningRef.current || epoch !== turnEpochRef.current) return;
          if (!reply.trim()) setErrorMsg("No response — please try again.");
          setState("listening");
          void listenOnceRef.current();
        } finally {
          handlingRef.current = false;
        }
      },
      onError: (err) => {
        if (!runningRef.current) return;
        const msg = err instanceof Error ? err.message : "Microphone error";
        setErrorMsg(msg);
        setState("error");
        if (!captureOnly) {
          setTimeout(() => runningRef.current && void listenOnceRef.current(), 1200);
        }
      },
    });
  };

  const startSession = useCallback(() => {
    if (runningRef.current) return;
    runningRef.current = true;
    handlingRef.current = false;
    void listenOnceRef.current();
  }, []);

  useEffect(() => {
    if (!autoStart || !supported) return;
    startSession();
    return () => stopSession();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- mount/unmount lifecycle only
  }, []);

  function handleCancel() {
    stopSession();
    onClose();
  }

  const statusLabel =
    state === "listening" && speakingNow
      ? "Hearing you…"
      : state === "listening"
        ? "Start speaking"
        : state === "thinking"
          ? "Processing…"
          : state === "error"
            ? "Something went wrong"
            : "Ready";

  return (
    <div className="flex flex-col">
      <div className="flex items-start justify-between gap-3 pb-4">
        <div className="min-w-0">
          <h2 id="voice-input-title" className="font-display font-bold text-accent text-lg">Voice input</h2>
          <p className="text-xs text-muted mt-1 leading-relaxed">
            {captureOnly
              ? "Speak your question — when you pause, it goes to chat like typed text."
              : "Speak naturally — pauses auto-send."}
          </p>
        </div>
        <button
          type="button"
          onClick={handleCancel}
          aria-label="Close voice"
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl text-muted shadow-neu active:shadow-neu-inset-sm"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="flex flex-col items-center gap-5 py-4">
        <div className="relative flex flex-col items-center gap-3">
          <VoiceBubble
            state={state}
            speaking={speakingNow}
            compact
            onClick={() => {
              if (state === "error" || state === "idle") {
                startSession();
              }
            }}
          />
          <p
            className={cn(
              "text-sm font-display font-semibold capitalize",
              state === "listening" ? "text-accent" : "text-muted",
            )}
          >
            {statusLabel}
          </p>
        </div>

        {!supported && (
          <p className="text-sm text-muted text-center max-w-xs px-2">
            Microphone not available. Use Chrome or Firefox on HTTPS.
          </p>
        )}

        {errorMsg && (
          <p className="text-xs text-rose-600 text-center max-w-xs px-2">{errorMsg}</p>
        )}
      </div>

      <div className="pt-2 flex justify-center">
        <button
          type="button"
          onClick={handleCancel}
          className="inline-flex items-center gap-2 rounded-2xl px-5 py-2.5 text-sm font-semibold text-muted shadow-neu-sm min-h-[44px] hover:text-accent transition-colors"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}

/** @deprecated use VoiceSession */
export function VoiceRoom(props: { language: string }) {
  return (
    <VoiceSession language={props.language} autoStart onClose={() => {}} />
  );
}
