import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import type { AudioInputMode } from "../types";

export function VoiceInputMode({
  value,
  onChange,
  disabled,
}: {
  value: AudioInputMode;
  onChange: (mode: AudioInputMode) => void;
  disabled?: boolean;
}) {
  return (
    <RadioGroup
      aria-label="Mode du microphone"
      value={value}
      disabled={disabled}
      onValueChange={(next) => {
        if (next === "hands_free" || next === "push_to_talk") onChange(next);
      }}
      className="mx-auto flex w-fit max-w-full items-stretch gap-1 rounded-full bg-muted p-1"
    >
      {(["hands_free", "push_to_talk"] as const).map((mode) => (
        <Label
          key={mode}
          className={cn(
            "flex min-h-11 items-center cursor-pointer justify-center rounded-full px-3 text-center text-xs font-medium has-focus-visible:ring-2 has-focus-visible:ring-ring sm:px-4 sm:text-sm",
            mode === value
              ? "bg-card text-primary-text shadow-xs"
              : "text-muted-foreground",
          )}
        >
          <RadioGroupItem className="sr-only" value={mode} />
          {mode === "hands_free" ? "Mains libres" : "Appuyer pour parler"}
        </Label>
      ))}
    </RadioGroup>
  );
}
