import { useEffect, useState } from "react";
import { Bell } from "lucide-react";
import { Notification, getNotifications, markRead } from "@/lib/utilities";

export function NotificationCenter() {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<Notification[]>([]);
  const unread = items.filter((n) => !n.read).length;

  async function load() {
    setItems(await getNotifications());
  }

  useEffect(() => {
    load();
    const t = setInterval(load, 20000);
    return () => clearInterval(t);
  }, []);

  function openFeedback(n: Notification) {
    const m = n.meta;
    if (m?.type === "feedback_request" && m.reminder_id && m.service) {
      window.dispatchEvent(
        new CustomEvent("purawasi:feedback", {
          detail: {
            reminder_id: m.reminder_id,
            service: m.service,
            district: m.district,
            interest_id: m.interest_id,
          },
        }),
      );
      setOpen(false);
    }
  }

  return (
    <div className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        className="relative grid place-items-center rounded-2xl bg-base h-10 w-10 shadow-neu text-muted hover:text-accent transition-colors duration-300"
        aria-label="Notifications"
      >
        <Bell className="h-5 w-5" />
        {unread > 0 && (
          <span className="absolute -top-1 -right-1 grid place-items-center h-5 w-5 rounded-full bg-accent text-white text-[10px] font-bold">
            {unread}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 mt-2 w-[min(20rem,calc(100vw-2rem))] rounded-2xl sm:rounded-neu bg-base p-3 shadow-neu z-20 max-h-[70dvh] overflow-y-auto">
          {items.length === 0 ? (
            <p className="text-sm text-muted p-3">No notifications yet.</p>
          ) : (
            <ul className="space-y-2">
              {items.map((n) => (
                <li
                  key={n.id}
                  onClick={() => {
                    if (!n.read) markRead(n.id).then(load);
                    openFeedback(n);
                  }}
                  className={`rounded-2xl p-3 cursor-pointer ${
                    n.read ? "shadow-neu-inset-sm" : "shadow-neu border border-accent-gold/20"
                  }`}
                >
                  <p className="font-display font-semibold text-sm text-foreground">{n.title}</p>
                  <p className="text-xs text-muted mt-0.5">{n.body}</p>
                  {n.meta?.type === "feedback_request" && (
                    <p className="mt-1.5 text-xs font-semibold text-accent">Tap to share feedback →</p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
