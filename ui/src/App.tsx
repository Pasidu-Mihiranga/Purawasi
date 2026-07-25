import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Gauge, Languages, Menu, X } from "lucide-react";
import { ChatWindow } from "@/components/chat/ChatWindow";
import { SessionSidebar } from "@/components/chat/SessionSidebar";
import { NotificationCenter } from "@/components/NotificationCenter";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { cn } from "@/lib/cn";
import {
  ensureGuestIdentity,
  getFeedbackDue,
  getHealth,
  getMyProfile,
  signOutCitizen,
  type SessionInfo,
} from "@/lib/api";
import { resetDraft } from "@/lib/chatSessionStore";
import { ForYouPanel } from "@/components/ForYouPanel";
import { TrackSummary } from "@/components/tracks/TrackSummary";
import { MyServicesPanel } from "@/components/tracks/MyServicesPanel";
import { BottomNav, type Surface } from "@/components/nav/BottomNav";
import { getActionCenter } from "@/lib/tasks";
import { KycModal } from "@/components/KycModal";
import { FeedbackPopup, type FeedbackRequest } from "@/components/FeedbackPopup";
import { useAutoBandwidth } from "@/lib/useAutoBandwidth";
import { beginKeycloakLogin, clearKeycloakSession, completeKeycloakLogin } from "@/lib/keycloak";
import { ServicesPanel } from "@/components/services/ServicesPanel";
import { DocumentsPanel } from "@/components/documents/DocumentsPanel";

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
  // Reopen the last conversation on refresh (the id persists in localStorage and
  // the session itself now survives restarts via the file-backed store).
  const [activeId, setActiveId] = useState<string | null>(
    () => localStorage.getItem("purawasi_session_id"),
  );
  const [refreshKey, setRefreshKey] = useState(0);
  const [drawer, setDrawer] = useState(false);
  const [feedbackReq, setFeedbackReq] = useState<FeedbackRequest | null>(null);
  const [kycOpen, setKycOpen] = useState(false);
  const [kycNotice, setKycNotice] = useState<string | undefined>(undefined);
  const [userName, setUserName] = useState<string | null>(localStorage.getItem("purawasi_name"));
  const [askPrompt, setAskPrompt] = useState<{ text: string; nonce: number } | null>(null);
  const [translateOn, setTranslateOn] = useState(false);
  const [surface, setSurface] = useState<Surface>("chat");
  const [openTaskCount, setOpenTaskCount] = useState(0);

  useEffect(() => {
    completeKeycloakLogin()
      .then(async (profile) => {
        if (!profile) return ensureGuestIdentity();
        setUserName(profile.name);
        localStorage.setItem("purawasi_name", profile.name);
        // This first authenticated call still carries the old guest id as
        // X-User-Id, which is what lets the server move the anonymous history
        // onto the verified subject. Afterwards the guest identity is spent.
        await getMyProfile().catch(() => null);
        if (profile.sub) localStorage.setItem("purawasi_user_id", profile.sub);
        localStorage.removeItem("purawasi_token");
        localStorage.setItem("purawasi_role", "citizen");
        setRefreshKey((k) => k + 1);
        return undefined;
      })
      .catch(() => ensureGuestIdentity().catch(() => {}));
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

  // Open-step count drives the bottom-nav badge.
  useEffect(() => {
    const load = () =>
      getActionCenter()
        .then((d) => setOpenTaskCount(d.open_task_count))
        .catch(() => {});
    load();
    window.addEventListener("purawasi:tasks-updated", load);
    return () => window.removeEventListener("purawasi:tasks-updated", load);
  }, [refreshKey]);

  function newConversation() {
    resetDraft();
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
    <div className="flex flex-col gap-4">
      <SessionSidebar
        sessions={sessions}
        setSessions={setSessions}
        activeId={activeId}
        onSelect={selectSession}
        onNew={newConversation}
        refreshKey={refreshKey}
      />
      <ForYouPanel
        refreshKey={refreshKey}
        onAsk={(prompt) => {
          setAskPrompt({ text: prompt, nonce: Date.now() });
          setDrawer(false);
        }}
      />
      <TrackSummary refreshKey={refreshKey} onOpen={() => { setSurface("myservices"); setDrawer(false); }} />
    </div>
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
          <div className="flex min-w-0 items-center justify-end gap-1 sm:gap-2">
            {userName ? (
              <button
                type="button"
                onClick={() => {
                  // Sign-out must leave nothing of the account behind on screen:
                  // drop the identity, clear the open conversation, and start over
                  // as a fresh anonymous visitor.
                  signOutCitizen();
                  clearKeycloakSession();
                  setUserName(null);
                  setSessions([]);
                  setActiveId(null);
                  resetDraft();
                  ensureGuestIdentity()
                    .catch(() => {})
                    .finally(() => setRefreshKey((k) => k + 1));
                }}
                className="inline-flex items-center gap-1.5 rounded-2xl bg-base px-2.5 sm:px-3 py-1.5 text-[11px] sm:text-xs font-bold text-accent shadow-neu-sm transition-all duration-300 hover:shadow-neu min-h-[40px]"
                title="Signed in (demo) — tap to sign out"
              >
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-accent text-[10px] text-white">
                  {userName.charAt(0).toUpperCase()}
                </span>
                <span className="hidden max-w-[90px] truncate sm:inline">{userName.split(" ")[0]}</span>
              </button>
            ) : (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() =>
                    beginKeycloakLogin().catch(() => {
                      setKycNotice(
                        "Secure sign-in is unavailable right now. You can continue with the demo sign-in below, or keep chatting without an account.",
                      );
                      setKycOpen(true);
                    })
                  }
                  className="inline-flex items-center gap-1.5 rounded-2xl bg-accent px-2.5 sm:px-3 py-1.5 text-[11px] sm:text-xs font-bold text-white shadow-neu-sm transition-all duration-300 hover:-translate-y-px hover:shadow-neu-hover active:translate-y-0.5 min-h-[40px]"
                  title="Sign in with Keycloak"
                  aria-label="Sign in with Keycloak"
                >
                  <span className="hidden sm:inline">Sign in</span>
                  <span className="sm:hidden">Login</span>
                </button>
                <button
                  type="button"
                  onClick={() => setKycOpen(true)}
                  className="hidden min-h-[40px] rounded-2xl px-2 py-1.5 text-[11px] text-muted"
                  aria-label="Use demo KYC sign in"
                >
                  KYC
                </button>
              </div>
            )}
            <HealthBadge />
            <div className="hidden items-center gap-1 rounded-2xl bg-base p-1 shadow-neu-inset-sm md:flex">
              {([
                ["chat", "Chat"],
                ["myservices", "My Services"],
                ["services", "Explore"],
                ["documents", "Documents"],
              ] as const).map(([item, label]) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => setSurface(item)}
                  className={cn(
                    "min-h-[40px] rounded-xl px-2.5 py-1.5 text-[11px] font-semibold",
                    surface === item ? "bg-accent text-white shadow-neu-sm" : "text-muted",
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
            <button
              onClick={() => setManual(!lowBandwidth)}
              className={cn(
                "inline-flex items-center gap-1 rounded-2xl px-2 sm:px-3 py-1.5 text-[11px] sm:text-xs font-semibold transition-all duration-300 min-h-[40px]",
                lowBandwidth ? "shadow-neu-inset-sm text-accent" : "shadow-neu text-muted",
              )}
              aria-pressed={lowBandwidth}
              aria-label={lowBandwidth ? "Low-data mode on" : "Low-data mode off"}
              title={lowBandwidth ? "Low-data mode on" : "Low-data mode off"}
            >
              <Gauge className="h-4 w-4" />
              <span className="hidden sm:inline">{lowBandwidth ? "Low-data" : "Data"}</span>
            </button>
            <button
              type="button"
              onClick={() => setTranslateOn((v) => !v)}
              aria-pressed={translateOn}
              title={
                translateOn
                  ? "Translating answers to the selected language — tap to turn off"
                  : "Translate answers to the selected language"
              }
              className={cn(
                "hidden min-[420px]:inline-flex items-center gap-1 rounded-2xl px-2 py-1.5 text-[11px] sm:text-xs font-semibold transition-all duration-300 min-h-[40px]",
                translateOn ? "shadow-neu-inset-sm text-accent" : "shadow-neu text-muted",
              )}
            >
              <Languages className="h-4 w-4" />
              <span className="hidden sm:inline">Translate</span>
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
          {surface === "chat" ? (
            <ChatWindow
              language={language}
              lowBandwidth={lowBandwidth}
              sessionId={activeId}
              pendingAsk={askPrompt}
              translateTo={translateOn ? language : null}
              onTurn={onChatTurn}
              onSessionCreated={(id) => {
                if (!activeId) {
                  setActiveId(id);
                  localStorage.setItem("purawasi_session_id", id);
                }
                setRefreshKey((k) => k + 1);
              }}
            />
          ) : (
            <div className="p-2 sm:p-4">
              {surface === "myservices" && <MyServicesPanel refreshKey={refreshKey} />}
              {surface === "services" && <ServicesPanel />}
              {surface === "documents" && <DocumentsPanel />}
            </div>
          )}
        </section>
      </main>

      <BottomNav surface={surface} onSelect={setSurface} badge={openTaskCount} />

      {feedbackReq && (
        <FeedbackPopup
          request={feedbackReq}
          onClose={() => setFeedbackReq(null)}
          onDone={() => setFeedbackReq(null)}
        />
      )}

      {kycOpen && (
        <KycModal
          notice={kycNotice}
          onClose={() => {
            setKycOpen(false);
            setKycNotice(undefined);
          }}
          onSuccess={(name) => {
            setUserName(name);
            setKycOpen(false);
            setKycNotice(undefined);
            setRefreshKey((k) => k + 1);
          }}
        />
      )}
    </div>
  );
}
