// Adapted from chatcn VoiceSession. License: https://chatcn.dev/docs/license
import * as React from "react";
import { RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Transcript, type TranscriptSegment } from "./transcript";
import { VoiceControls, type VoiceControlsProps } from "./voice-controls";
import { cn } from "@/lib/utils";

export type VoiceSessionState =
  | "idle"
  | "connecting"
  | "listening"
  | "thinking"
  | "speaking"
  | "interrupted"
  | "muted"
  | "reconnecting"
  | "error"
  | "ended";

function useControllable<T>(
  value: T | undefined,
  initial: T,
  onChange?: (next: T) => void,
) {
  const [inner, setInner] = React.useState(initial);
  const current = value ?? inner;
  const set = React.useCallback(
    (next: T) => {
      if (value === undefined) setInner(next);
      onChange?.(next);
    },
    [value, onChange],
  );
  return [current, set] as const;
}

const LABELS: Record<VoiceSessionState, string> = {
  idle: "Prêt à commencer",
  connecting: "Connexion…",
  listening: "À votre écoute",
  thinking: "Réflexion en cours…",
  speaking: "L’examinateur parle",
  interrupted: "À vous de parler",
  muted: "Micro coupé",
  reconnecting: "Reconnexion…",
  error: "Connexion perdue",
  ended: "Session terminée",
};

interface VoiceSessionProps extends Omit<
  VoiceControlsProps,
  "captions" | "onCaptionsChange"
> {
  state: VoiceSessionState;
  title: string;
  segments: TranscriptSegment[];
  captions?: boolean;
  defaultCaptions?: boolean;
  onCaptionsChange?: (on: boolean) => void;
  onReconnect: () => void;
  visual: React.ReactNode;
  statusLabel?: string;
  settings?: React.ReactNode;
}

export function VoiceSession({
  state,
  title,
  segments,
  captions: captionsProp,
  defaultCaptions = true,
  onCaptionsChange,
  onReconnect,
  visual,
  statusLabel,
  settings,
  ...controls
}: VoiceSessionProps) {
  const [captions, setCaptions] = useControllable(
    captionsProp,
    defaultCaptions,
    onCaptionsChange,
  );
  const showTranscript = captions;
  const label = statusLabel ?? LABELS[state];
  return (
    <div
      data-slot="voice-session"
      data-mode="voice"
      data-session-state={state}
      className="flex min-w-0 flex-col rounded-b-3xl bg-card lg:rounded-bl-none text-card-foreground lg:min-h-[36rem] lg:flex-1"
    >
      <div
        data-slot="voice-session-stage"
        className={cn(
          "flex flex-col items-center justify-center gap-1 px-4 py-3 text-center sm:gap-2 sm:py-5",
          !showTranscript && "flex-1",
        )}
      >
        <div
          aria-hidden="true"
          className={cn(
            "grid place-items-center transition-[scale,margin] duration-200 motion-reduce:transition-none",
            showTranscript
              ? "-my-12 scale-[0.57] sm:-my-10 sm:scale-[0.64]"
              : "-my-6 scale-[0.8] sm:my-0 sm:scale-100",
          )}
        >
          {visual}
        </div>
        <div className="space-y-1">
          <h2 className="text-sm font-medium text-muted-foreground">{title}</h2>
          <p
            data-slot="voice-session-status"
            role="status"
            className="text-xl font-bold tracking-tight"
          >
            {label}
          </p>
          {state === "error" && (
            <p className="max-w-sm text-sm text-muted-foreground">
              Vérifiez votre connexion puis réessayez. La transcription reste
              disponible.
            </p>
          )}
        </div>
      </div>
      {showTranscript && (
        <Transcript
          segments={segments}
          userLabel="Vous"
          assistantLabel="Examinateur"
          className="min-h-36 basis-40 scroll-mb-56 border-t bg-surface-muted lg:basis-48"
        />
      )}
      <footer className="sticky bottom-0 z-10 space-y-3 rounded-b-3xl border-t lg:rounded-bl-none bg-card px-3 py-4 pb-[max(1rem,env(safe-area-inset-bottom))] lg:static">
        {state === "error" ? (
          <div className="flex justify-center">
            <Button size="xl" onClick={onReconnect}>
              <RotateCcw aria-hidden="true" />
              Se reconnecter
            </Button>
          </div>
        ) : (
          settings
        )}
        <VoiceControls
          {...controls}
          captions={captions}
          onCaptionsChange={setCaptions}
        />
      </footer>
    </div>
  );
}
