import { useEffect, useMemo, useRef, useState } from "react";
import { Mic, Square } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import {
  VoiceSession,
  type VoiceSessionState,
} from "@/components/ui/chatcn/voice-session";
import type { TranscriptSegment } from "@/components/ui/chatcn/transcript";
import { ParticlesOrb } from "@/registry/orbe/particles-orb/particles-orb";
import type { OrbState } from "@/registry/lib/orb-state";
import type { useSpeakingWebRTC } from "../useSpeakingWebRTC";
import type { LiveTranscriptEntry } from "../useDuplexAudioEngine";
import { VoiceInputMode } from "./VoiceInputMode";

type Audio = ReturnType<typeof useSpeakingWebRTC>;

const orbStates: Record<VoiceSessionState, OrbState> = {
  idle: "idle",
  connecting: "connecting",
  listening: "listening",
  thinking: "thinking",
  speaking: "speaking",
  interrupted: "listening",
  muted: "disabled",
  reconnecting: "connecting",
  error: "error",
  ended: "idle",
};

function sessionState(audio: Audio, interrupted: boolean): VoiceSessionState {
  if (audio.isReconnecting) return "reconnecting";
  if (["failed", "closed", "disconnected"].includes(audio.connectionState))
    return "error";
  if (audio.connectionState !== "connected") return "connecting";
  if (audio.isPttActive) return "listening";
  if (audio.aiState === "speaking" || audio.aiState === "thinking")
    return audio.aiState;
  if (audio.isMuted) return "muted";
  if (interrupted) return "interrupted";
  return audio.aiState;
}

// The provider streams partial words, including their own whitespace.
function transcriptTurns(
  entries: LiveTranscriptEntry[],
  speaking: boolean,
): TranscriptSegment[] {
  const turns: TranscriptSegment[] = [];
  for (const [index, entry] of entries.entries()) {
    const role = entry.role === "examiner" ? "assistant" : "user";
    const previous = turns.at(-1);
    if (
      previous &&
      previous.role === role &&
      entries[index - 1].turnId === entry.turnId &&
      !previous.interrupted
    ) {
      previous.text += entry.text;
      previous.interrupted = entry.interrupted;
    } else {
      turns.push({
        id: entry.id,
        role,
        text: entry.text,
        interrupted: entry.interrupted,
      });
    }
  }
  const last = turns.at(-1);
  if (last?.role === "assistant" && !last.interrupted) last.live = speaking;
  return turns;
}

interface Props {
  audio: Audio;
  practice: boolean;
  busy: boolean;
  onEnd: () => void;
  endLabel: string;
}

export function AiVoiceSession({
  audio,
  practice,
  busy,
  onEnd,
  endLabel,
}: Props) {
  const [acknowledged, setAcknowledged] = useState(audio.interruptionCount);
  useEffect(() => {
    if (!audio.interruptionCount) return;
    const timeout = setTimeout(
      () => setAcknowledged(audio.interruptionCount),
      800,
    );
    return () => clearTimeout(timeout);
  }, [audio.interruptionCount]);
  const state = sessionState(audio, audio.interruptionCount !== acknowledged);
  const manual = audio.audioInputMode === "push_to_talk";
  const connected =
    audio.connectionState === "connected" && !audio.isReconnecting;
  const capturing =
    connected && !audio.isMuted && (!manual || audio.isPttActive);
  const levelRef = useRef<number | undefined>(undefined);
  useEffect(() => {
    levelRef.current =
      state === "speaking"
        ? audio.examinerVolume
        : state === "listening"
          ? capturing
            ? audio.candidateVolume
            : 0
          : undefined;
  }, [state, capturing, audio.examinerVolume, audio.candidateVolume]);
  const segments = useMemo(
    () => transcriptTurns(audio.transcripts, audio.aiState === "speaking"),
    [audio.transcripts, audio.aiState],
  );
  return (
    <VoiceSession
      title="Examinateur Virtuel TEF"
      state={state}
      segments={segments}
      defaultCaptions={practice}
      statusLabel={
        manual && state === "listening"
          ? audio.isPttActive
            ? "Vous parlez"
            : "À vous de parler"
          : undefined
      }
      visual={
        <ParticlesOrb
          state={orbStates[state]}
          size={224}
          levelRef={levelRef}
          label="Examinateur virtuel"
          speed={state === "speaking" ? 1 : state === "thinking" ? 0.7 : 0.5}
        />
      }
      settings={
        <div className="space-y-3">
          <Progress
            aria-label="Niveau du microphone"
            value={capturing ? audio.micLevel : 0}
            className="mx-auto h-1 w-28"
            indicatorClassName="transition-none"
          />
          <VoiceInputMode
            value={audio.audioInputMode}
            disabled={busy || !connected}
            onChange={(mode) => {
              if (mode === audio.audioInputMode) return;
              if (audio.isPttActive) audio.togglePtt();
              if (audio.isMuted) audio.toggleMute();
              audio.setAudioInputMode(mode);
            }}
          />
          {manual && (
            <Button
              variant={audio.isPttActive ? "default" : "outline"}
              className="mx-auto flex min-h-11"
              disabled={busy || !connected}
              aria-keyshortcuts="T"
              aria-pressed={audio.isPttActive}
              onClick={audio.togglePtt}
            >
              {audio.isPttActive ? (
                <>
                  <Square aria-hidden="true" />
                  Finir de parler
                </>
              ) : (
                <>
                  <Mic aria-hidden="true" />
                  Parler
                </>
              )}{" "}
              (T)
            </Button>
          )}
        </div>
      }
      muted={audio.isMuted}
      onMutedChange={manual ? undefined : audio.toggleMute}
      disabled={busy}
      endLabel={endLabel}
      onEnd={onEnd}
      onReconnect={audio.reconnect}
    />
  );
}
