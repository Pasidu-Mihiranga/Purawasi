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
    <div className="inline-flex rounded-2xl bg-base p-1 shadow-neu-inset">
      {LANGS.map((l) => (
        <button
          key={l.code}
          onClick={() => {
            onChange(l.code);
            i18n.changeLanguage(l.code);
            localStorage.setItem("purawasi_lang", l.code);
          }}
          className={cn(
            "rounded-xl px-3 py-1.5 text-sm font-display font-semibold transition-all duration-300",
            value === l.code ? "bg-base text-accent shadow-neu-sm" : "text-muted",
          )}
        >
          {l.label}
        </button>
      ))}
    </div>
  );
}
