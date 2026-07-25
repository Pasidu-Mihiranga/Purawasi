import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Mic, Paperclip, Send, Square, Waves } from "lucide-react";
import { cn } from "@/lib/cn";
import { NeuInput } from "@/components/neu";
import {
  getTurns,
  mirofishStatus,
  runMirofish,
  streamChat,
  uploadDocument,
} from "@/lib/api";
import {
  appendMessages,
  getMessages,
  isLoaded,
  isRunning,
  markLoaded,
  migrateSession,
  patchLastAssistant,
  sessionKey,
  setMessages,
  setRunning,
  subscribe,
  DRAFT_SESSION,
} from "@/lib/chatSessionStore";
import { DISTRICTS } from "@/lib/services";
import { createSpeechQueue, stopSpeaking, textForSpeech } from "@/lib/voice";
import { MessageBubble } from "./MessageBubble";
import { VoiceSession } from "@/components/voice/VoiceRoom";
import type { Block, Message, RouteInfo, Source, Stage } from "./types";

export function ChatWindow({
  language,
  lowBandwidth,
  sessionId,
  pendingAsk,
  translateTo,
  onTurn,
  onSessionCreated,
}: {
  language: string;
  lowBandwidth: boolean;
  sessionId?: string | null;
  pendingAsk?: { text: string; nonce: number } | null;
  translateTo?: string | null;
  onTurn?: () => void;
  onSessionCreated?: (id: string) => void;
}) {
  const { t } = useTranslation();
  const key = sessionKey(sessionId);
  const [, setRev] = useState(0);
  useEffect(() => subscribe(() => setRev((n) => n + 1)), []);
  const messages = getMessages(key);
  const busy = isRunning(key);

  const [input, setInput] = useState("");
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [miroOn, setMiroOn] = useState(false);
  const [miroAvail, setMiroAvail] = useState(false);
  const [district, setDistrict] = useState(localStorage.getItem("purawasi_district") ?? "");
  const [speaking, setSpeaking] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const runKeyRef = useRef(key);
  const activeVoiceTextRef = useRef<string | null>(null);
  const speechRef = useRef<ReturnType<typeof createSpeechQueue> | null>(null);

  useEffect(() => {
    runKeyRef.current = key;
  }, [key]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, key]);

  useEffect(() => {
    mirofishStatus().then(setMiroAvail).catch(() => {});
  }, []);

  // Load history when opening a saved session — skip if a live agent run is in progress.
  useEffect(() => {
    if (!sessionId) {
      if (!isRunning(DRAFT_SESSION) && getMessages(DRAFT_SESSION).length === 0) {
        setMessages(DRAFT_SESSION, []);
      }
      return;
    }
    if (isRunning(sessionId) || isLoaded(sessionId)) return;
    getTurns(sessionId)
      .then((turns) => {
        if (isRunning(sessionId)) return;
        setMessages(
          sessionId,
          turns.map((x) => ({
            role: x.role,
            content: x.content,
            language: x.language,
            timings: x.timings,
            route: x.route,
            blocks: x.blocks as Block[] | undefined,
          })),
        );
        markLoaded(sessionId);
      })
      .catch(() => setMessages(sessionId, []));
  }, [sessionId]);

  const updateAssistant = (runKey: string, patch: Partial<Message>) =>
    patchLastAssistant(runKey, patch);

  async function runTurn(text: string) {
    const runKey = sessionKey(sessionId);
    runKeyRef.current = runKey;
    setRunning(runKey, true);

    const stages: Stage[] = [];
    let sources: Source[] = [];
    let route: RouteInfo | undefined;
    const blocks: Block[] = [];

    appendMessages(runKey,
      { role: "user", content: text },
      { role: "assistant", content: "", stages, streaming: true },
    );

    await streamChat(
      text,
      { language, lowBandwidth, district },
      {
        onMeta: ({ session_id }) => {
          if (!session_id || runKeyRef.current === session_id) return;
          const prev = runKeyRef.current;
          migrateSession(prev, session_id);
          runKeyRef.current = session_id;
          onSessionCreated?.(session_id);
        },
        onStage: (s) => {
          const rk = runKeyRef.current;
          const idx = stages.findIndex((x) => x.stage === s.stage);
          if (idx >= 0) stages[idx] = s;
          else stages.push(s);
          updateAssistant(rk, { stages: [...stages] });
        },
        onToken: (tok) => {
          const rk = runKeyRef.current;
          const msgs = getMessages(rk);
          const copy = [...msgs];
          const last = copy[copy.length - 1];
          copy[copy.length - 1] = { ...last, content: last.content + tok };
          setMessages(rk, copy);
        },
        onSources: (s) => {
          sources = s as Source[];
          updateAssistant(runKeyRef.current, { sources });
        },
        onRoute: (r) => {
          route = r;
          updateAssistant(runKeyRef.current, { route });
        },
        onBlock: (b) => {
          blocks.push(b as Block);
          updateAssistant(runKeyRef.current, { blocks: [...blocks] });
        },
        onDone: (_full, meta) => {
          const rk = runKeyRef.current;
          updateAssistant(rk, {
            streaming: false,
            sources,
            route,
            blocks,
            timings: meta?.timings,
          });
          setRunning(rk, false);
          markLoaded(rk);
          onTurn?.();
        },
        onError: (e) => {
          const rk = runKeyRef.current;
          updateAssistant(rk, { content: `⚠️ ${e}`, streaming: false });
          setRunning(rk, false);
        },
      },
    );
  }

  async function speakAssistantAnswer(runKey: string) {
    if (lowBandwidth || (language !== "si" && language !== "ta")) return;
    const msgs = getMessages(runKey);
    const last = msgs[msgs.length - 1];
    const content = textForSpeech(last?.content ?? "");
    if (!last || last.role !== "assistant" || !content) return;
    speechRef.current?.cancel();
    const queue = createSpeechQueue(language);
    speechRef.current = queue;
    setSpeaking(true);
    try {
      queue.push(content);
      await queue.flush();
    } finally {
      if (speechRef.current === queue) speechRef.current = null;
      setSpeaking(false);
    }
  }

  function stopSpeakingNow() {
    speechRef.current?.cancel();
    speechRef.current = null;
    stopSpeaking();
    setSpeaking(false);
  }

  async function handleVoiceTranscript(text: string) {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    if (activeVoiceTextRef.current === trimmed) return;
    activeVoiceTextRef.current = trimmed;
    stopSpeaking();
    speechRef.current?.cancel();
    try {
      if (miroOn) await runMiroTurn(trimmed);
      else {
        await runTurn(trimmed);
        await speakAssistantAnswer(runKeyRef.current);
      }
    } finally {
      if (activeVoiceTextRef.current === trimmed) activeVoiceTextRef.current = null;
    }
  }

  async function runMiroTurn(text: string) {
    const runKey = sessionKey(sessionId);
    setRunning(runKey, true);
    appendMessages(runKey,
      { role: "user", content: text },
      {
        role: "assistant",
        content: "Running swarm simulation…",
        streaming: true,
        route: { kind: "service", label: "MiroFish · prediction" },
      },
    );
    const res = await runMirofish(text);
    updateAssistant(runKey, {
      streaming: false,
      content: res.error ? `⚠️ ${res.error}` : res.response || "(no prediction returned)",
    });
    setRunning(runKey, false);
    markLoaded(runKey);
    onTurn?.();
  }

  async function send() {
    const text = input.trim();
    if (!text || busy) return;
    setInput("");
    if (miroOn) await runMiroTurn(text);
    else await runTurn(text);
  }

  // Run a prompt pushed from outside (e.g. a "Suggested for you" chip).
  const lastAskNonceRef = useRef(0);
  useEffect(() => {
    if (!pendingAsk || pendingAsk.nonce === lastAskNonceRef.current) return;
    if (isRunning(sessionKey(sessionId))) return;
    lastAskNonceRef.current = pendingAsk.nonce;
    void runTurn(pendingAsk.text);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- run once per nonce
  }, [pendingAsk?.nonce]);

  async function onAttach(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || busy) return;
    e.target.value = "";
    const runKey = sessionKey(sessionId);
    setRunning(runKey, true);
    appendMessages(runKey,
      { role: "user", content: `📎 ${file.name}` },
      { role: "assistant", content: "Analyzing your document…", streaming: true },
    );
    try {
      const report = await uploadDocument(file);
      updateAssistant(runKey, {
        streaming: false,
        content: report.summary || "Here's what I found in your document.",
        blocks: [{ kind: "doc_report", data: report }],
      });
      markLoaded(runKey);
      onTurn?.();
    } catch (err) {
      updateAssistant(runKey, { streaming: false, content: `⚠️ ${(err as Error).message}` });
    }
    setRunning(runKey, false);
  }

  return (
    <>
    <div className="flex flex-col h-[calc(100dvh-7rem)] sm:h-[calc(100dvh-8.5rem)] md:h-[72vh]">
      <div className="flex-1 overflow-y-auto space-y-3 sm:space-y-4 px-0.5 py-2 overscroll-contain">
        {messages.length === 0 && (
          <div className="text-center text-muted py-16 animate-fade-in">
            <p className="text-lg font-display font-semibold text-foreground">
              {t("welcome_title")}
            </p>
            <p>{t("welcome_sub")}</p>
            <p className="mt-2 text-xs">
              Type, speak, or attach a document — I'll figure out what you need.
            </p>
          </div>
        )}
        {messages.map((m, i) => (
          <MessageBubble key={i} message={m} translateTo={translateTo} />
        ))}
        <div ref={endRef} />
      </div>

      {speaking && (
        <div className="flex justify-center pb-1">
          <button
            type="button"
            onClick={stopSpeakingNow}
            className="inline-flex items-center gap-2 rounded-2xl bg-accent px-4 py-2 text-xs font-semibold text-white shadow-neu transition-all hover:-translate-y-px active:translate-y-0.5 animate-fade-in-up"
            aria-label="Stop the assistant from speaking"
          >
            <Square className="h-3.5 w-3.5 fill-current" />
            Stop speaking
          </button>
        </div>
      )}

      <div className="shrink-0 border-t border-accent-gold/20 pt-2 sm:pt-3 space-y-2">
        <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
          <select
            value={district}
            onChange={(e) => {
              setDistrict(e.target.value);
              localStorage.setItem("purawasi_district", e.target.value);
            }}
            aria-label="Your district"
            className="min-h-[40px] w-full min-w-0 flex-1 rounded-xl bg-base px-2.5 py-2 text-xs text-foreground shadow-neu-inset-sm outline-none min-[420px]:w-auto sm:flex-none sm:px-3"
          >
            <option value="">All districts</option>
            {DISTRICTS.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
          {miroAvail && (
            <button
              onClick={() => setMiroOn((v) => !v)}
              className={cn(
                "inline-flex items-center gap-1 rounded-xl px-2.5 py-2 text-[11px] sm:text-xs font-semibold transition-all duration-300 min-h-[40px]",
                miroOn ? "text-accent shadow-neu-inset-sm" : "text-muted shadow-neu-sm",
              )}
              aria-pressed={miroOn}
            >
              <Waves className="h-3.5 w-3.5 shrink-0" />
              Predictions {miroOn ? "ON" : "OFF"}
            </button>
          )}
        </div>
        <div className="flex items-end gap-1.5 sm:gap-2">
          <input ref={fileRef} type="file" className="hidden" onChange={onAttach}
                 accept="image/*,application/pdf" />
          <button
            onClick={() => fileRef.current?.click()}
            disabled={busy}
            aria-label="Attach a document"
            className="flex h-11 w-11 sm:h-12 sm:w-12 shrink-0 items-center justify-center rounded-2xl text-muted shadow-neu transition-all duration-300 hover:text-accent active:shadow-neu-inset-sm disabled:opacity-50"
          >
            <Paperclip className="h-5 w-5" />
          </button>
          <button
            onClick={async () => {
              try {
                await navigator.mediaDevices.getUserMedia({ audio: true });
              } catch {
                /* VoiceSession shows a clear error if permission is denied */
              }
              setVoiceOpen(true);
            }}
            aria-label="Speak"
            className="flex h-11 w-11 sm:h-12 sm:w-12 shrink-0 items-center justify-center rounded-2xl text-muted shadow-neu transition-all duration-300 hover:text-accent active:shadow-neu-inset-sm"
          >
            <Mic className="h-5 w-5" />
          </button>
          <NeuInput
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && send()}
            placeholder={t("ask_placeholder")}
            aria-label={t("ask_placeholder")}
            className="min-h-[44px] text-base sm:text-sm"
          />
          <button
            onClick={send}
            disabled={busy}
            aria-label={t("send")}
            className="flex h-11 w-11 sm:h-12 sm:w-12 shrink-0 items-center justify-center rounded-2xl bg-accent text-white shadow-neu transition-all duration-300 hover:-translate-y-px hover:shadow-neu-hover active:translate-y-0.5 active:shadow-neu-inset-sm disabled:opacity-50 disabled:pointer-events-none"
          >
            <Send className="h-5 w-5" />
          </button>
        </div>
      </div>
    </div>

    {voiceOpen && (
      <div
        className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/30 backdrop-blur-sm p-0 sm:p-4"
        onClick={() => setVoiceOpen(false)}
      >
        <div
          className="relative w-full sm:max-w-md rounded-t-3xl sm:rounded-neu bg-base shadow-neu p-5 sm:p-6 pb-[max(1.25rem,env(safe-area-inset-bottom))] animate-fade-in-up"
          onClick={(e) => e.stopPropagation()}
          role="dialog"
          aria-labelledby="voice-input-title"
        >
          <VoiceSession
            language={language}
            district={district || undefined}
            lowBandwidth={lowBandwidth}
            autoStart
            onClose={() => setVoiceOpen(false)}
            onTranscript={(text) => {
              setVoiceOpen(false);
              void handleVoiceTranscript(text);
            }}
          />
        </div>
      </div>
    )}
    </>
  );
}
