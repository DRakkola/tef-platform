// Adapted from chatcn VoiceControls. License: https://chatcn.dev/docs/license
import type { ComponentProps, ReactNode } from "react";
import { Captions, Mic, MicOff, PhoneOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipTrigger,
  TooltipContent,
  TooltipProvider,
} from "@/components/ui/tooltip";

function VoiceControlButton({
  label,
  pressed,
  children,
  ...props
}: ComponentProps<typeof Button> & {
  label: string;
  pressed: boolean;
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          type="button"
          size="icon"
          className="size-12 [&_svg]:size-5"
          variant={pressed ? "secondary" : "outline"}
          aria-label={label}
          aria-pressed={pressed}
          {...props}
        >
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent side="top">{label}</TooltipContent>
    </Tooltip>
  );
}

export interface VoiceControlsProps {
  muted: boolean;
  onMutedChange?: (muted: boolean) => void;
  captions: boolean;
  onCaptionsChange: (on: boolean) => void;
  onEnd?: () => void;
  endLabel: string;
  disabled?: boolean;
  children?: ReactNode;
}

export function VoiceControls({
  muted,
  onMutedChange,
  captions,
  onCaptionsChange,
  onEnd,
  endLabel,
  disabled,
  children,
}: VoiceControlsProps) {
  return (
    <TooltipProvider delayDuration={300}>
      <div
        data-slot="voice-controls"
        role="group"
        aria-label="Commandes audio"
        className="flex flex-wrap items-center justify-center gap-2 sm:gap-3"
      >
        {onMutedChange && (
          <VoiceControlButton
            label={muted ? "Réactiver le micro" : "Couper le micro"}
            pressed={muted}
            disabled={disabled}
            onClick={() => onMutedChange(!muted)}
          >
            {muted ? <MicOff aria-hidden="true" /> : <Mic aria-hidden="true" />}
          </VoiceControlButton>
        )}
        {children}
        <VoiceControlButton
          label={
            captions ? "Masquer la transcription" : "Afficher la transcription"
          }
          pressed={captions}
          onClick={() => onCaptionsChange(!captions)}
        >
          <Captions aria-hidden="true" />
        </VoiceControlButton>
        {onEnd && (
          <Button
            type="button"
            size="xl"
            aria-label={endLabel}
            data-slot="voice-controls-end"
            disabled={disabled}
            onClick={onEnd}
          >
            <PhoneOff aria-hidden="true" /> Terminer
          </Button>
        )}
      </div>
    </TooltipProvider>
  );
}
