import { Clock } from "lucide-react";
import { cn } from "@/lib/utils";

export interface SpeakingTimerProps {
  remainingSeconds: number;
  className?: string;
  preparation?: boolean;
}

export function SpeakingTimer({
  remainingSeconds,
  className,
  preparation,
}: SpeakingTimerProps) {
  const isWarning = remainingSeconds > 0 && remainingSeconds <= 300; // < 5 min
  const isCritical = remainingSeconds > 0 && remainingSeconds <= 60; // < 1 min
  const isExpired = remainingSeconds <= 0;

  const formatTimer = (secs: number) => {
    if (!secs || isNaN(secs) || secs <= 0) return "00:00";
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
  };

  return (
    <div
      role="timer"
      aria-label={`${preparation ? "Préparation" : "Temps restant"} : ${formatTimer(remainingSeconds)}`}
      className={cn(
        "flex items-center gap-1.5 px-2.5 py-1 rounded-md tabular-nums text-sm font-semibold border transition-colors",
        preparation
          ? "bg-muted text-foreground border-border"
          : isExpired
            ? "bg-destructive/15 text-destructive border-destructive/30"
            : isCritical
              ? "bg-destructive/10 text-destructive border-destructive/20 motion-safe:animate-pulse"
              : isWarning
                ? "bg-warning/10 text-warning border-warning/20"
                : "bg-muted/60 text-foreground border-border/80",
        className,
      )}
    >
      <Clock
        className={cn(
          "size-3.5 shrink-0",
          preparation
            ? "text-muted-foreground"
            : isCritical || isExpired
              ? "text-destructive"
              : isWarning
                ? "text-warning"
                : "text-muted-foreground",
        )}
      />
      <span>{formatTimer(remainingSeconds)}</span>
    </div>
  );
}
