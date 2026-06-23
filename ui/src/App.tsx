import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Menu, X } from "lucide-react";
import { ChatWindow } from "@/components/chat/ChatWindow";
import { SessionSidebar } from "@/components/chat/SessionSidebar";
import { NotificationCenter } from "@/components/NotificationCenter";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { cn } from "@/lib/cn";
import { createGuest, getFeedbackDue, getHealth, type SessionInfo } from "@/lib/api";
import { FeedbackPopup, type FeedbackRequest } from "@/components/FeedbackPopup";
import { useAutoBandwidth } from "@/lib/useAutoBandwidth";

function HealthBadge() {
  const [ok, setOk] = useState<boolean | null>(null);
  const model = "gemini-2.5-flash";
  useEffect(() => {
    getHealth()
      .then((h) => setOk(h?.status === "ok"))
      .catch(() => setOk(false));
  }, []);
  return (
    <div className="hidden items-center gap-2 rounded-2xl bg-base px-3 py-1.5 text-xs shadow-neu-inset-sm sm:flex">
      <span
        className={cn(
          "h-2 w-2 rounded-full",
          ok == null ? "bg-placeholder" : ok ? "bg-accent-secondary" : "bg-rose-500",
        )}
      />
      <span className="text-muted">{ok == null ? "…" : ok ? "Healthy" : "Offline"}</span>
      <span className="text-foreground">· {model}</span>
    </div>
  );
}

export default function App() {
  const { t } = useTranslation();
  const [language, setLanguage] = useState(localStorage.getItem("purawasi_lang") ?? "en");
  const { lowBandwidth, setManual } = useAutoBandwidth();
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [drawer, setDrawer] = useState(false);
  const [feedbackReq, setFeedbackReq] = useState<FeedbackRequest | null>(null);
  const [kycDemoNote, setKycDemoNote] = useState(false);

  useEffect(() => {
    if (!localStorage.getItem("purawasi_user_id")) createGuest().catch(() => {});
  }, []);

  // After a scheduled visit reminder fires, prompt for post-visit feedback.
  useEffect(() => {
    const poll = () =>
      getFeedbackDue().then((rows) => {
        if (rows.length > 0 && !feedbackReq) {
          const r = rows[0];
          setFeedbackReq({
            reminder_id: r.id,
            service: r.service,
            district: r.district,
            interest_id: r.interest_id,
          });
        }
      });
    poll();
    const id = setInterval(poll, 30000);
    return () => clearInterval(id);
  }, [feedbackReq]);

  useEffect(() => {
    const handler = (e: Event) => {
      const detail = (e as CustomEvent).detail as FeedbackRequest;
      if (detail?.reminder_id) setFeedbackReq(detail);
    };
    window.addEventListener("purawasi:feedback", handler);
    return () => window.removeEventListener("purawasi:feedback", handler);
  }, []);

  function newConversation() {
    setActiveId(null);
    localStorage.removeItem("purawasi_session_id");
    setDrawer(false);
  }

  function onChatTurn() {
    setRefreshKey((k) => k + 1);
    const sid = localStorage.getItem("purawasi_session_id");
    if (sid) setActiveId(sid);
  }

  function selectSession(id: string) {
    setActiveId(id);
    localStorage.setItem("purawasi_session_id", id);
    setDrawer(false);
  }

  const sidebar = (
    <SessionSidebar
      sessions={sessions}
      setSessions={setSessions}
      activeId={activeId}
      onSelect={selectSession}
      onNew={newConversation}
      refreshKey={refreshKey}
    />
  );

  return (
    <div className="min-h-screen min-h-[100dvh] bg-base flex flex-col">
      <header className="sticky top-0 z-20 backdrop-blur bg-base/90 border-b border-accent-gold/10 pt-[env(safe-area-inset-top)]">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-2 sm:gap-3 px-3 sm:px-4 py-2 sm:py-3">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0">
            <button
              className="md:hidden flex h-10 w-10 items-center justify-center rounded-2xl text-muted shadow-neu active:shadow-neu-inset-sm"
              onClick={() => setDrawer((v) => !v)}
              aria-label="Toggle conversations"
            >
              {drawer ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <img
              src="/logo.png"
              alt=""
              className="h-10 w-10 shrink-0 rounded-full object-cover shadow-neu-sm ring-1 ring-accent-gold/40"
              width={40}
              height={40}
            />
            <div className="min-w-0">
              <h1 className="text-base sm:text-lg font-extrabold leading-none truncate">{t("app_name")}</h1>
              <p className="hidden text-xs text-muted sm:block">{t("tagline")}</p>
            </div>
          </div>
          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            <button
              type="button"
              onClick={() => {
                setKycDemoNote(true);
                window.setTimeout(() => setKycDemoNote(false), 3200);
              }}
              className="inline-flex items-center gap-1.5 rounded-2xl bg-accent px-2.5 sm:px-3 py-1.5 text-[11px] sm:text-xs font-bold text-white shadow-neu-sm transition-all duration-300 hover:-translate-y-px hover:shadow-neu-hover active:translate-y-0.5 min-h-[36px]"
              title="Demo placeholder — not connected to a real KYC provider"
            >
              <img src="/logo.png" alt="" className="h-4 w-4 rounded-full object-cover" width={16} height={16} />
              <span className="hidden sm:inline">KYC Sign in</span>
              <span className="sm:hidden">KYC</span>
            </button>
            <HealthBadge />
            <button
              onClick={() => setManual(!lowBandwidth)}
              className={cn(
                "hidden sm:inline-flex rounded-2xl px-2.5 sm:px-3 py-1.5 text-[11px] sm:text-xs font-semibold transition-all duration-300 min-h-[36px] items-center",
                lowBandwidth ? "shadow-neu-inset-sm text-accent" : "shadow-neu text-muted",
              )}
              aria-pressed={lowBandwidth}
            >
              {lowBandwidth ? "Low-data" : "Data"}
            </button>
            <NotificationCenter />
            <LanguageSwitcher value={language} onChange={setLanguage} />
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-6xl flex-1 gap-2 sm:gap-4 px-2 sm:px-4 py-2 sm:py-4 min-h-0">
        {/* Desktop sidebar */}
        <aside className="hidden w-64 shrink-0 rounded-neu bg-base p-3 shadow-neu md:block">
          {sidebar}
        </aside>

        {/* Mobile drawer */}
        {drawer && (
          <div className="fixed inset-0 z-30 md:hidden" onClick={() => setDrawer(false)}>
            <div className="absolute inset-0 bg-black/20" />
            <aside
              className="absolute left-0 top-0 h-full w-72 bg-base p-4 shadow-neu animate-slide-in-left"
              onClick={(e) => e.stopPropagation()}
            >
              {sidebar}
            </aside>
          </div>
        )}

        <section className="min-w-0 flex-1 flex flex-col rounded-2xl sm:rounded-neu bg-base p-1 sm:p-5 shadow-neu min-h-0">
          <ChatWindow
            language={language}
            lowBandwidth={lowBandwidth}
            sessionId={activeId}
            onTurn={onChatTurn}
            onSessionCreated={(id) => {
              if (!activeId) {
                setActiveId(id);
                localStorage.setItem("purawasi_session_id", id);
              }
              setRefreshKey((k) => k + 1);
            }}
          />
        </section>
      </main>

      {feedbackReq && (
        <FeedbackPopup
          request={feedbackReq}
          onClose={() => setFeedbackReq(null)}
          onDone={() => setFeedbackReq(null)}
        />
      )}

      {kycDemoNote && (
        <div
          role="status"
          className="fixed bottom-4 left-1/2 z-50 -translate-x-1/2 rounded-2xl bg-accent px-4 py-3 text-sm font-semibold text-white shadow-neu animate-fade-in-up max-w-[min(20rem,calc(100vw-2rem))] text-center"
        >
          Demo only — KYC sign-in will connect to Sri Lanka digital ID.
        </div>
      )}
    </div>
  );
}
