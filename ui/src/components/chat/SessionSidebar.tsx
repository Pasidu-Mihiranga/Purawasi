import { useEffect, useState } from "react";
import { Loader2, MessagesSquare, Plus } from "lucide-react";
import { cn } from "@/lib/cn";
import { listSessions, type SessionInfo } from "@/lib/api";
import { isRunning, subscribe } from "@/lib/chatSessionStore";

export function SessionSidebar({
  sessions,
  setSessions,
  activeId,
  onSelect,
  onNew,
  refreshKey,
}: {
  sessions: SessionInfo[];
  setSessions: (s: SessionInfo[]) => void;
  activeId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
  refreshKey: number;
}) {
  const [, setRev] = useState(0);
  useEffect(() => subscribe(() => setRev((n) => n + 1)), []);

  useEffect(() => {
    listSessions().then(setSessions).catch(() => {});
  }, [refreshKey, setSessions]);

  return (
    <div className="flex h-full flex-col gap-3">
      <button
        onClick={onNew}
        className="flex items-center justify-center gap-2 rounded-2xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-neu transition-all duration-300 hover:-translate-y-px hover:shadow-neu-hover active:translate-y-0.5"
      >
        <Plus className="h-4 w-4" /> New conversation
      </button>
      <div className="flex-1 space-y-1.5 overflow-y-auto pr-1">
        {sessions.length === 0 && (
          <p className="px-2 py-4 text-center text-xs text-muted">No past chats yet.</p>
        )}
        {sessions.map((s) => (
          <button
            key={s.session_id}
            onClick={() => onSelect(s.session_id)}
            className={cn(
              "flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-sm transition-all duration-300 animate-slide-in-left",
              activeId === s.session_id
                ? "text-accent shadow-neu-inset-sm"
                : "text-muted hover:text-foreground",
            )}
          >
            <MessagesSquare className="h-3.5 w-3.5 shrink-0" />
            <span className="truncate flex-1">{s.title || "New conversation"}</span>
            {isRunning(s.session_id) && (
              <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-accent" aria-label="Agents running" />
            )}
          </button>
        ))}
      </div>
    </div>
  );
}
