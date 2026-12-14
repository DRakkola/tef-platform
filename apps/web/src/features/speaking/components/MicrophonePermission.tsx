import { useState } from "react";
import { Mic, CheckCircle2, AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { ParticlesOrb } from "@/registry/orbe/particles-orb/particles-orb";
import type { AudioInputMode } from "../types";
import { VoiceInputMode } from "./VoiceInputMode";

export interface MicrophonePermissionProps {
  hasPermission: boolean | null;
  onRequestPermission: () => Promise<boolean>;
  onContinue: () => void | Promise<void>;
  isChecking?: boolean;
  audioInputMode?: AudioInputMode;
  onAudioInputModeChange?: (mode: AudioInputMode) => void;
  micLevel?: number;
  showOrb?: boolean;
  consent?: React.ReactNode;
}

export function MicrophonePermission({
  hasPermission,
  onRequestPermission,
  onContinue,
  isChecking = false,
  audioInputMode = "hands_free",
  onAudioInputModeChange,
  micLevel = 0,
  showOrb = false,
  consent,
}: MicrophonePermissionProps) {
  const [pending, setPending] = useState(false);
  const busy = pending || isChecking;
  async function advance() {
    if (busy) return;
    setPending(true);
    try {
      if (hasPermission) await onContinue();
      else await onRequestPermission();
    } finally {
      setPending(false);
    }
  }
  return (
    <Card className="mx-auto w-full max-w-md rounded-3xl">
      <CardHeader className="items-center text-center">
        {showOrb ? (
          <div aria-hidden="true" className="-my-3">
            <ParticlesOrb
              size={160}
              state={
                hasPermission === false
                  ? "error"
                  : hasPermission
                    ? "listening"
                    : "idle"
              }
            />
          </div>
        ) : (
          <Mic aria-hidden="true" className="mb-2 size-6 text-primary" />
        )}
        <CardTitle as="h2" className="text-xl sm:text-xl">
          {hasPermission === false
            ? "Autorisation microphone refusée"
            : hasPermission
              ? "Vérifiez votre micro"
              : "Accès au microphone requis"}
        </CardTitle>
        <CardDescription>
          {hasPermission
            ? "Dites quelques mots pour vérifier que la barre bouge."
            : "Autorisez l’accès au micro pour tester le son avant de rejoindre la séance. La caméra reste désactivée."}
        </CardDescription>
      </CardHeader>
      {hasPermission !== null && (
        <CardContent className="space-y-4 text-center">
          {hasPermission && (
            <>
              <div className="space-y-3 rounded-2xl bg-surface-muted p-4">
                <p
                  role="status"
                  className="flex items-center justify-center gap-2 text-sm font-medium text-success"
                >
                  <CheckCircle2 className="size-4" aria-hidden="true" />
                  Microphone activé et validé
                </p>
                <Progress
                  aria-label="Niveau du microphone"
                  value={micLevel}
                  indicatorClassName="transition-none"
                />
              </div>
              {onAudioInputModeChange && (
                <>
                  <VoiceInputMode
                    value={audioInputMode}
                    onChange={onAudioInputModeChange}
                    disabled={busy}
                  />
                  <p className="text-sm text-muted-foreground">
                    {audioInputMode === "hands_free"
                      ? "Parlez naturellement. Utilisez un casque pour limiter l’écho."
                      : "Appuyez sur le bouton ou sur la touche T pour parler, puis à nouveau pour finir."}
                  </p>
                </>
              )}
            </>
          )}
          {hasPermission === false && (
            <Alert variant="destructive" className="text-left">
              <AlertCircle aria-hidden="true" />
              <AlertTitle>Comment réactiver votre microphone</AlertTitle>
              <AlertDescription>
                Cliquez sur l'icône de cadenas ou de réglages à gauche de
                l’adresse. Autorisez le microphone, vérifiez qu’il est branché
                et réessayez.
              </AlertDescription>
            </Alert>
          )}
        </CardContent>
      )}
      {hasPermission && consent && <CardContent>{consent}</CardContent>}
      <CardFooter>
        <Button size="xl" className="w-full" disabled={busy} onClick={advance}>
          <Mic aria-hidden="true" />
          {busy
            ? "Préparation…"
            : hasPermission
              ? "Rejoindre la session"
              : "Autoriser le microphone"}
        </Button>
      </CardFooter>
    </Card>
  );
}
