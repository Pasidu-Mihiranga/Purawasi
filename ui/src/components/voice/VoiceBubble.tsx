import { Mic } from "lucide-react";
import { cn } from "@/lib/cn";

export type VoiceState = "idle" | "listening" | "thinking" | "speaking" | "error";

const STATE_STYLES: Record<VoiceState, string> = {
  idle: "text-muted",
  listening: "text-accent",
  thinking: "text-accent-gold",
  speaking: "text-accent-secondary",
  error: "text-rose-500",
};

/** Pulsing mic disc — compact on mobile, larger on desktop. */
export function VoiceBubble({
  state,
  speaking = false,
  compact = false,
  onClick,
}: {
  state: VoiceState;
  speaking?: boolean;
  compact?: boolean;
  onClick: () => void;
}) {
  const outer = compact ? "h-36 w-36 sm:h-44 sm:w-44" : "h-56 w-56";
  const mid = compact ? "h-28 w-28 sm:h-36 sm:w-36" : "h-44 w-44";
  const inner = compact ? "h-20 w-20 sm:h-24 sm:w-24" : "h-32 w-32";
  const mic = compact ? "h-7 w-7 sm:h-8 sm:w-8" : "h-8 w-8";

  return (
    <button
      type="button"
      onClick={onClick}
      disabled={state === "listening" || state === "thinking"}
      aria-label={
        state === "idle" || state === "error"
          ? "Tap to start listening"
          : state === "listening"
            ? "Listening"
            : "Processing speech"
      }
      className={cn(
        "relative grid place-items-center touch-manipulation",
        (state === "idle" || state === "error") && "cursor-pointer",
        (state === "listening" || state === "thinking") && "cursor-default",
      )}
    >
      {(state === "listening" || speaking) && (
        <div
          className={cn(
            "absolute rounded-full border-2 border-accent/40 animate-pulse-ring",
            outer,
          )}
        />
      )}
      <div className={cn("absolute rounded-full bg-base shadow-neu-inset", outer)} />
      <div
        className={cn(
          "absolute rounded-full bg-base shadow-neu transition-all duration-500",
          mid,
          (state === "listening" || speaking) && "scale-105 ring-2 ring-accent/30",
        )}
      />
      <div className={cn("absolute rounded-full bg-base shadow-neu-inset-sm", inner)} />
      <div
        className={cn(
          "relative grid place-items-center rounded-full bg-base shadow-neu transition-all duration-300",
          compact ? "h-14 w-14 sm:h-16 sm:w-16" : "h-20 w-20",
          state !== "idle" && "scale-105",
        )}
      >
        <Mic
          className={cn(
            mic,
            "transition-colors duration-300",
            STATE_STYLES[state],
            speaking && "animate-pulse",
          )}
        />
      </div>
    </button>
  );
}
