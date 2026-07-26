import { useTranslation } from "react-i18next";
import { cn } from "@/lib/cn";

const LANGS: { code: string; label: string }[] = [
  { code: "en", label: "EN" },
  { code: "si", label: "සිං" },
  { code: "ta", label: "தமிழ்" },
];

/** Segmented inset pill (plan §10). */
export function LanguageSwitcher({
  value,
  onChange,
}: {
  value: string;
  onChange: (code: string) => void;
}) {
  const { i18n } = useTranslation();
  return (
    <div className="inline-flex shrink-0 rounded-2xl bg-base p-0.5 shadow-neu-inset sm:p-1">
      {LANGS.map((l) => (
        <button
          key={l.code}
          onClick={() => {
            onChange(l.code);
            i18n.changeLanguage(l.code);
            localStorage.setItem("purawasi_lang", l.code);
          }}
          aria-pressed={value === l.code}
          aria-label={`Switch language to ${l.label}`}
          className={cn(
            // Tighter horizontal padding on phones: three language chips plus the
            // other header controls overflowed a 360px viewport.
            "min-h-[40px] rounded-xl px-2 py-1.5 font-display text-xs font-semibold transition-all duration-300 sm:px-3 sm:text-sm",
            value === l.code ? "bg-base text-accent shadow-neu-sm" : "text-muted",
          )}
        >
          {l.label}
        </button>
      ))}
    </div>
  );
}
