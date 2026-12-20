import { useEffect, useEffectEvent, useId, useRef, useState } from "react";
import {
  Check,
  ChevronDown,
  CircleAlert,
  LoaderCircle,
  Pause,
  Play,
  RotateCcw,
  Volume2,
  VolumeX,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Progress } from "@/components/ui/progress";
import { Slider } from "@/components/ui/slider";
import { cn } from "@/lib/utils";

export interface AudioPlayerProps {
  src?: string | null;
  title: string;
  description?: string;
  variant?: "panel" | "inline" | "button";
  showButtonTitle?: boolean;
  allowPause?: boolean;
  allowSeek?: boolean;
  allowReplay?: boolean;
  allowSpeed?: boolean;
  /** Optional normalized amplitude peaks in playback order. */
  waveformPeaks?: readonly number[];
  preload?: "none" | "metadata" | "auto";
  onLoadedMetadata?: () => void;
  onLoadedData?: () => void;
  onPlaybackChange?: (
    position: { time: number; duration: number } | null,
  ) => void;
  onMediaError?: () => void;
  onRetry?: () => void;
  className?: string;
}

const speeds = [0.75, 1, 1.25, 1.5];
const touchTarget = "min-h-(--touch-target) min-w-(--touch-target)";
const formatSpeed = (rate: number) => `${rate.toLocaleString("fr-FR")}×`;
const defaultWaveform = [
  0.14, 0.32, 0.51, 0.27, 0.67, 0.89, 0.52, 0.3, 0.55, 0.8, 1, 0.65, 0.37, 0.21,
  0.42, 0.74, 0.61, 0.36, 0.22, 0.12, 0.3, 0.47, 0.57, 0.83, 0.96, 0.68, 0.51,
  0.74, 0.9, 0.58, 0.39, 0.28, 0.48, 0.65, 0.44, 0.26, 0.14, 0.25, 0.43, 0.66,
  0.53, 0.33, 0.51, 0.72, 0.49, 0.38, 0.22, 0.12,
];

function Waveform({
  peaks,
  progress,
}: {
  peaks?: readonly number[];
  progress: number;
}) {
  const playedBars = progress * defaultWaveform.length;
  return (
    <div
      aria-hidden="true"
      data-slot="audio-waveform"
      className="grid h-11 grid-flow-col auto-cols-fr items-center gap-0.5 sm:gap-1"
    >
      {defaultWaveform.map((placeholder, index) => {
        const sample =
          peaks?.[Math.floor((index / defaultWaveform.length) * peaks.length)];
        const amplitude =
          sample !== undefined && Number.isFinite(sample)
            ? Math.max(0, Math.min(1, sample))
            : placeholder;
        return (
          <span
            key={index}
            data-played={index + 0.5 <= playedBars}
            className="mx-auto w-full max-w-1.5 rounded-full bg-input data-[played=true]:bg-primary-text"
            style={{ height: `${12 + amplitude * 88}%` }}
          />
        );
      })}
    </div>
  );
}

let activePlayer:
  { audio: HTMLAudioElement; canPause: () => boolean } | undefined;

function releaseAudio(audio: HTMLAudioElement) {
  if (activePlayer?.audio === audio) activePlayer = undefined;
}

function formatTime(time: number) {
  const seconds = Math.floor(time % 60)
    .toString()
    .padStart(2, "0");
  return `${Math.floor(time / 60)}:${seconds}`;
}

function AudioPlayerControls({
  src,
  title,
  variant,
  showButtonTitle,
  allowPause = true,
  allowSeek = true,
  allowReplay = true,
  allowSpeed = false,
  waveformPeaks,
  preload = variant === "panel" ? "metadata" : "none",
  onPlaybackChange,
  onLoadedMetadata,
  onLoadedData,
  onMediaError,
  onRetry,
}: AudioPlayerProps & { src: string }) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const canPause = useRef(allowPause);
  const [hasPlayed, setHasPlayed] = useState(false);
  const [state, setState] = useState<
    "idle" | "loading" | "playing" | "paused" | "ended" | "error"
  >("idle");
  const [elapsed, setElapsed] = useState(0);
  const [duration, setDuration] = useState(0);
  const [muted, setMuted] = useState(false);
  const [rate, setRate] = useState(1);
  const [playbackBlocked, setPlaybackBlocked] = useState(false);

  useEffect(() => {
    canPause.current = allowPause;
  }, [allowPause]);

  const clearPlayback = useEffectEvent(() => onPlaybackChange?.(null));
  useEffect(() => {
    const audio = audioRef.current;
    return () => {
      clearPlayback();
      audio?.pause();
      if (audio) releaseAudio(audio);
    };
  }, []);

  function syncTime(audio: HTMLAudioElement) {
    if (!audio.paused && !audio.ended && Number.isFinite(audio.duration))
      onPlaybackChange?.({ time: audio.currentTime, duration: audio.duration });
    setElapsed(audio.currentTime);
    setDuration(Number.isFinite(audio.duration) ? audio.duration : 0);
  }

  const tick = useEffectEvent(() => {
    const audio = audioRef.current;
    if (audio && !audio.paused && Number.isFinite(audio.duration))
      onPlaybackChange?.({ time: audio.currentTime, duration: audio.duration });
  });
  const followsTranscript = !!onPlaybackChange;
  useEffect(() => {
    if (!followsTranscript || state !== "playing") return;
    const timer = window.setInterval(tick, 60);
    return () => window.clearInterval(timer);
  }, [followsTranscript, state]);

  const active = state === "playing" || state === "loading";
  const finished = state === "ended";
  const failed = state === "error";
  const locked =
    (!allowPause && active) ||
    (!allowReplay && (finished || (failed && hasPlayed)));

  async function togglePlayback() {
    const audio = audioRef.current;
    if (!audio || locked) return;
    if (failed && onRetry) {
      onRetry();
      return;
    }
    if (!audio.paused) {
      audio.pause();
      return;
    }

    const previous = activePlayer;
    if (previous && previous.audio !== audio && !previous.audio.paused) {
      if (!previous.canPause()) {
        setPlaybackBlocked(true);
        return;
      }
      previous.audio.pause();
    }

    setPlaybackBlocked(false);
    if (failed) {
      audio.load();
      audio.playbackRate = rate;
    }
    if (finished) audio.currentTime = 0;
    setState("loading");
    activePlayer = { audio, canPause: () => canPause.current };
    try {
      await audio.play();
    } catch (error) {
      if (
        activePlayer?.audio !== audio ||
        (error instanceof DOMException && error.name === "AbortError")
      )
        return;
      releaseAudio(audio);
      setState("error");
      onMediaError?.();
    }
  }

  function seek(time: number) {
    const audio = audioRef.current;
    if (!audio || !duration) return;
    audio.currentTime = Math.min(time, duration);
    syncTime(audio);
    if (finished && audio.currentTime < duration) setState("paused");
    if (allowReplay && audio.paused && audio.currentTime === duration)
      setState("ended");
  }

  const loading = state === "loading";
  const pauseAction = allowPause
    ? { label: "Pause", icon: Pause }
    : { label: "En écoute", icon: Volume2 };
  const { label: playLabel, icon: PlayIcon } = {
    idle: { label: "Écouter", icon: Play },
    loading: { label: allowPause ? "Pause" : "Chargement", icon: LoaderCircle },
    playing: pauseAction,
    paused: { label: "Reprendre", icon: Play },
    ended: allowReplay
      ? { label: "Réécouter", icon: RotateCcw }
      : { label: "Écoute terminée", icon: Check },
    error: locked
      ? { label: "Lecture interrompue", icon: CircleAlert }
      : { label: "Réessayer", icon: RotateCcw },
  }[state];
  const position = duration > 0 ? Math.min(elapsed, duration) : 0;
  const canSeek = allowSeek && !failed && (allowReplay || !finished);
  const inline = variant === "inline";
  const progress = duration ? position / duration : 0;
  const elapsedText = formatTime(elapsed);
  const durationText = duration ? formatTime(duration) : "–:–";
  const valueText = duration
    ? `${formatTime(position)} sur ${durationText}`
    : undefined;
  const progressIndicator = (
    <Progress
      value={duration ? progress * 100 : null}
      className="sr-only"
      aria-label={`Progression de la lecture · ${title}`}
      aria-valuetext={valueText}
    />
  );
  const waveform = <Waveform progress={progress} peaks={waveformPeaks} />;
  const seekSlider = (
    <Slider
      min={0}
      max={Math.ceil(duration) || 1}
      step={1}
      value={[position === duration ? Math.ceil(position) : position]}
      disabled={!duration}
      thumbLabel={`Position de lecture · ${title}`}
      thumbValueText={valueText}
      onValueChange={([time]) => seek(time)}
      track={inline ? undefined : waveform}
      className={inline ? undefined : "mx-2 h-12 w-auto px-0"}
      thumbClassName={
        inline
          ? undefined
          : "h-12 w-0.5 border-0 bg-ring ring-2 ring-surface-muted data-disabled:hidden"
      }
    />
  );
  const playIcon = (
    <PlayIcon
      aria-hidden="true"
      className={cn(
        loading && "motion-safe:animate-spin",
        PlayIcon === Play && "fill-current",
      )}
    />
  );
  const status = playbackBlocked
    ? "Terminez l’écoute en cours pour lire cet audio."
    : loading
      ? "Chargement de l’audio…"
      : finished
        ? "Écoute terminée."
        : active && !allowPause
          ? "Lecture en cours."
          : "";
  const showStatus =
    loading ||
    playbackBlocked ||
    (!allowPause && active) ||
    (finished && !allowReplay);

  return (
    <>
      <audio
        ref={audioRef}
        src={src}
        preload={preload}
        muted={muted}
        onLoadedMetadata={onLoadedMetadata}
        onLoadedData={onLoadedData}
        onDurationChange={(event) => syncTime(event.currentTarget)}
        onTimeUpdate={(event) => syncTime(event.currentTarget)}
        onWaiting={(event) => {
          if (!event.currentTarget.paused) setState("loading");
        }}
        onPlaying={(event) => {
          if (event.currentTarget.paused) return;
          syncTime(event.currentTarget);
          setHasPlayed(true);
          setState("playing");
        }}
        onPause={(event) => {
          const audio = event.currentTarget;
          if (!audio.paused) return;
          onPlaybackChange?.(null);
          releaseAudio(audio);
          if (!audio.ended && !audio.error) setState("paused");
        }}
        onEnded={(event) => {
          onPlaybackChange?.(null);
          releaseAudio(event.currentTarget);
          syncTime(event.currentTarget);
          setState("ended");
        }}
        onError={(event) => {
          onPlaybackChange?.(null);
          releaseAudio(event.currentTarget);
          setState("error");
          onMediaError?.();
        }}
      />

      {variant === "button" ? (
        <Button
          type="button"
          size={showButtonTitle ? "default" : "icon"}
          variant="ghost"
          className={touchTarget}
          aria-label={playLabel + " · " + title}
          title={playLabel + " · " + title}
          aria-pressed={active}
          aria-disabled={locked || undefined}
          onClick={() => void togglePlayback()}
        >
          {playIcon} {showButtonTitle && title}
        </Button>
      ) : (
        <Collapsible disabled={!inline || !duration || !canSeek}>
          <div
            className={cn(
              "flex min-w-0 flex-wrap items-center gap-1.5",
              !inline && "gap-2",
            )}
          >
            <Button
              type="button"
              aria-label={`${playLabel} · ${title}`}
              aria-disabled={locked || undefined}
              onClick={() => {
                void togglePlayback();
              }}
              size="icon"
              variant={
                inline ? "ghost" : finished && locked ? "secondary" : "default"
              }
              className={cn(
                touchTarget,
                "aria-disabled:cursor-default motion-reduce:transition-none motion-reduce:active:transform-none",
                inline
                  ? "relative size-12 p-0 hover:bg-transparent"
                  : "w-auto gap-2 px-4",
              )}
            >
              {inline ? (
                <>
                  <span
                    aria-hidden="true"
                    data-slot="audio-progress-ring"
                    className="absolute inset-0 rounded-full"
                    style={{
                      background: `conic-gradient(var(--primary-text) ${progress * 100}%, var(--input) 0)`,
                    }}
                  />
                  <span
                    className={cn(
                      "relative flex size-10 items-center justify-center rounded-full border-2 border-card bg-primary text-primary-foreground group-hover/button:bg-primary-pressed",
                      finished &&
                        locked &&
                        "bg-card text-foreground group-hover/button:bg-card",
                    )}
                  >
                    {playIcon}
                  </span>
                </>
              ) : (
                <>
                  {playIcon}
                  <span>{playLabel}</span>
                </>
              )}
            </Button>

            {inline ? (
              duration && canSeek ? (
                <CollapsibleTrigger asChild>
                  <Button
                    type="button"
                    variant="ghost"
                    aria-label={`Position de lecture ${valueText} · ${title}`}
                    className={cn(
                      touchTarget,
                      "gap-1.5 px-2 text-xs tabular-nums [&>svg]:size-3",
                    )}
                  >
                    {elapsedText} / {durationText}
                    <ChevronDown
                      aria-hidden="true"
                      className="group-aria-expanded/button:rotate-180"
                    />
                  </Button>
                </CollapsibleTrigger>
              ) : (
                <span className="px-2 text-xs tabular-nums text-muted-foreground">
                  {elapsedText} / {durationText}
                </span>
              )
            ) : (
              <div className="flex-1" />
            )}

            <Button
              type="button"
              size="icon"
              variant="ghost"
              aria-label={`${muted ? "Activer" : "Couper"} le son · ${title}`}
              onClick={() => setMuted(!muted)}
              className={cn(touchTarget, muted && "bg-muted text-foreground")}
            >
              {muted ? (
                <VolumeX aria-hidden="true" />
              ) : (
                <Volume2 aria-hidden="true" />
              )}
            </Button>

            {allowSpeed && (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    type="button"
                    variant="outline"
                    className={cn(touchTarget, "px-2.5 text-xs tabular-nums")}
                    aria-label={`Vitesse de lecture ${formatSpeed(rate)} · ${title}`}
                  >
                    {formatSpeed(rate)}
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent
                  align="end"
                  className="motion-reduce:animate-none"
                >
                  <DropdownMenuLabel>Vitesse de lecture</DropdownMenuLabel>
                  <DropdownMenuRadioGroup
                    value={String(rate)}
                    onValueChange={(value) => {
                      const nextRate = Number(value);
                      if (audioRef.current)
                        audioRef.current.playbackRate = nextRate;
                      setRate(nextRate);
                    }}
                  >
                    {speeds.map((speed) => (
                      <DropdownMenuRadioItem
                        key={speed}
                        value={String(speed)}
                        className="min-h-11 tabular-nums"
                      >
                        {formatSpeed(speed)}
                      </DropdownMenuRadioItem>
                    ))}
                  </DropdownMenuRadioGroup>
                </DropdownMenuContent>
              </DropdownMenu>
            )}
          </div>
          {inline ? (
            <>
              {progressIndicator}
              <CollapsibleContent className="mt-1 min-w-36 rounded-lg bg-surface-muted px-2">
                {canSeek && seekSlider}
              </CollapsibleContent>
            </>
          ) : (
            <div className="mt-2 rounded-xl bg-surface-muted p-2 sm:px-3">
              {canSeek ? (
                seekSlider
              ) : (
                <div className="px-2 py-0.5">
                  {progressIndicator}
                  {waveform}
                </div>
              )}
              <div
                className="flex justify-between gap-1 px-2 text-xs font-medium tabular-nums text-muted-foreground"
                aria-hidden="true"
              >
                <span className="text-primary-text">{elapsedText}</span>
                <span>{durationText}</span>
              </div>
            </div>
          )}
        </Collapsible>
      )}

      <p
        role="status"
        className={cn(
          showStatus ? "mt-2 text-xs text-muted-foreground" : "sr-only",
          finished && !inline && "sr-only",
        )}
      >
        {status}
      </p>
      {failed && !onMediaError && (
        <Alert variant="destructive" className="mt-2">
          <CircleAlert aria-hidden="true" />
          <AlertTitle>Lecture audio impossible</AlertTitle>
          <AlertDescription>
            {locked
              ? "Cette écoute a été interrompue."
              : "Sélectionnez Réessayer pour relancer la lecture."}
          </AlertDescription>
        </Alert>
      )}
    </>
  );
}

export function AudioPlayer({
  className,
  variant = "panel",
  ...props
}: AudioPlayerProps) {
  const titleId = useId();
  const content = props.src ? (
    <AudioPlayerControls
      key={props.src}
      {...props}
      src={props.src}
      variant={variant}
    />
  ) : (
    <Alert role="status">
      <CircleAlert aria-hidden="true" />
      <AlertTitle>Audio indisponible</AlertTitle>
    </Alert>
  );

  if (variant === "button")
    return <div className={cn("min-w-0", className)}>{content}</div>;
  if (variant === "inline") {
    return (
      <div
        role="group"
        aria-label={props.title}
        data-slot="audio-player"
        className={cn("min-w-0", className)}
      >
        {content}
      </div>
    );
  }

  return (
    <Card
      role="group"
      aria-labelledby={titleId}
      data-slot="audio-player"
      className={cn("min-w-0 rounded-2xl", className)}
    >
      <CardHeader className="p-4 sm:p-5">
        <CardTitle id={titleId} className="break-words leading-snug">
          {props.title}
        </CardTitle>
        {props.description && (
          <CardDescription>{props.description}</CardDescription>
        )}
      </CardHeader>
      <CardContent className="px-4 pb-4 sm:px-5 sm:pb-5">{content}</CardContent>
    </Card>
  );
}
