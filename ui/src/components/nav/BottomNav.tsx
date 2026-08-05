import { FileText, ListTodo, MessageSquare, Sparkles } from "lucide-react";
import { cn } from "@/lib/cn";

export type Surface = "chat" | "services" | "documents" | "myservices";

const ITEMS: { id: Surface; label: string; icon: typeof MessageSquare }[] = [
  { id: "chat", label: "Chat", icon: MessageSquare },
  { id: "myservices", label: "My Services", icon: ListTodo },
  { id: "services", label: "Explore", icon: Sparkles },
  { id: "documents", label: "Documents", icon: FileText },
];

/**
 * Persistent mobile navigation.
 *
 * The previous build only rendered a surface switcher at `lg` and above, and
 * its small-screen fallback lived *inside* the non-chat branch — so from Chat
 * on a phone there was no way to reach Services or Documents at all. This bar
 * is the fix, not a styling change.
 */
export function BottomNav({
  surface,
  onSelect,
  badge = 0,
}: {
  surface: Surface;
  onSelect: (surface: Surface) => void;
  badge?: number;
}) {
  return (
    <nav
      aria-label="Main navigation"
      className="sticky bottom-0 z-20 border-t border-accent-gold/10 bg-base/95 backdrop-blur md:hidden"
      style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
    >
      <ul className="mx-auto flex max-w-6xl">
        {ITEMS.map(({ id, label, icon: Icon }) => {
          const active = surface === id;
          return (
            <li key={id} className="min-w-0 flex-1">
              <button
                type="button"
                onClick={() => onSelect(id)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative flex min-h-[56px] w-full flex-col items-center justify-center gap-0.5 px-1 py-1.5 transition-colors",
                  active ? "text-accent" : "text-muted",
                )}
              >
                <span className="relative">
                  <Icon className="h-5 w-5" />
                  {id === "myservices" && badge > 0 && (
                    <span className="absolute -right-2 -top-1.5 grid h-4 min-w-[16px] place-items-center rounded-full bg-accent px-1 text-[9px] font-bold text-white">
                      {badge > 9 ? "9+" : badge}
                    </span>
                  )}
                </span>
                <span className="w-full truncate text-center text-[10px] font-semibold leading-tight">
                  {label}
                </span>
                {active && (
                  <span className="absolute inset-x-3 top-0 h-0.5 rounded-full bg-accent" />
                )}
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
