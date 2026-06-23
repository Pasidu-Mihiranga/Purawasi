/** Raised step nodes along an inset track (plan §10). */
export function JourneyTimeline({ steps }: { steps: string[] }) {
  if (!steps.length) return null;
  return (
    <div className="relative pl-2">
      <div className="absolute left-[18px] top-2 bottom-2 w-1 rounded-full bg-base shadow-neu-inset-sm" />
      <ol className="space-y-4">
        {steps.map((s, i) => (
          <li key={i} className="flex items-center gap-4 relative">
            <div className="grid place-items-center rounded-full bg-base shadow-neu h-9 w-9 text-sm font-display font-bold text-accent shrink-0 z-10">
              {i + 1}
            </div>
            <span className="text-foreground">{s}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
