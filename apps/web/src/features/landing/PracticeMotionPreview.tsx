import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type RefObject,
} from "react";
import { Headphones, Pause, Play, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ParticlesOrb } from "@/registry/orbe/particles-orb/particles-orb";

const listeningDuration = 12;
const speakingDuration = 16;
const motionQuery = "(prefers-reduced-motion: reduce)";
const listeningHeights = [
  18, 32, 52, 28, 67, 89, 52, 30, 55, 80, 100, 65, 37, 21, 42, 74, 61, 36, 22,
  47, 57, 83, 96, 68, 51, 74, 90, 58, 39, 28, 48, 65, 44, 26, 16,
];
function usePreviewPlayback(
  ref: RefObject<HTMLDivElement | null>,
  duration: number,
  onProgress?: (progress: number) => void,
) {
  const [visible, setVisible] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(
    () =>
      typeof IntersectionObserver === "undefined" ||
      (window.matchMedia?.(motionQuery)?.matches ?? true),
  );
  const position = useRef(0);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [paused, setPaused] = useState(false);
  const finished = elapsedSeconds >= duration;
  const running = visible && !reducedMotion && !paused && !finished;

  useEffect(() => {
    const target = ref.current;
    if (!target || typeof IntersectionObserver === "undefined") return;

    let inView = false;
    const updateVisibility = () => setVisible(inView && !document.hidden);
    const observer = new IntersectionObserver(
      ([entry]) => {
        inView = entry.intersectionRatio >= 0.5;
        updateVisibility();
      },
      { threshold: 0.5 },
    );
    const media = window.matchMedia?.(motionQuery);
    const updateMotion = (event: MediaQueryListEvent) =>
      setReducedMotion(event.matches);
    observer.observe(target);
    document.addEventListener("visibilitychange", updateVisibility);
    media?.addEventListener("change", updateMotion);
    return () => {
      observer.disconnect();
      document.removeEventListener("visibilitychange", updateVisibility);
      media?.removeEventListener("change", updateMotion);
    };
  }, [ref]);

  useEffect(() => {
    if (!running) return;

    const startedAt = performance.now() - position.current * 1_000;
    let lastSecond = Math.floor(position.current);
    let frame = requestAnimationFrame(tick);

    function tick(timestamp: number) {
      const seconds = Math.min(
        duration,
        Math.max(position.current, (timestamp - startedAt) / 1_000),
      );
      position.current = seconds;
      onProgress?.(seconds / duration);

      const wholeSecond = Math.floor(seconds);
      if (wholeSecond !== lastSecond) {
        lastSecond = wholeSecond;
        setElapsedSeconds(wholeSecond);
      }
      if (seconds < duration) frame = requestAnimationFrame(tick);
    }

    return () => cancelAnimationFrame(frame);
  }, [duration, onProgress, running]);

  function toggle() {
    if (finished) {
      position.current = 0;
      onProgress?.(0);
      setElapsedSeconds(0);
    }
    setPaused(!finished && !paused);
  }

  return { reducedMotion, elapsedSeconds, paused, finished, running, toggle };
}

function PreviewControl({
  label,
  paused,
  finished,
  onClick,
}: {
  label: string;
  paused: boolean;
  finished: boolean;
  onClick: () => void;
}) {
  const action = finished
    ? "Rejouer"
    : paused
      ? "Reprendre"
      : "Mettre en pause";
  const Icon = finished ? RotateCcw : paused ? Play : Pause;
  return (
    <Button
      type="button"
      size="icon"
      className="landing-primary size-11 rounded-full"
      aria-label={`${action} ${label}`}
      onClick={onClick}
    >
      <Icon className="size-4" aria-hidden="true" />
    </Button>
  );
}

const listeningBars = listeningHeights.map((height, index) => (
  <span key={index} style={{ height: `${height}%` }} />
));

function formatExcerptTime(seconds: number) {
  return `00:${String(seconds).padStart(2, "0")}`;
}

export function ListeningPlaybackPreview() {
  const ref = useRef<HTMLDivElement>(null);
  const waveform = useRef<HTMLDivElement>(null);
  const updateWaveform = useCallback((progress: number) => {
    waveform.current?.style.setProperty(
      "--playback-progress",
      String(progress),
    );
  }, []);
  const playback = usePreviewPlayback(ref, listeningDuration, updateWaveform);
  const elapsedSeconds = playback.reducedMotion
    ? listeningDuration / 2
    : playback.elapsedSeconds;

  return (
    <div
      ref={ref}
      className="space-y-3 rounded-2xl border bg-surface-muted p-3 sm:p-4"
    >
      <div className="flex items-center gap-3 text-left">
        {playback.reducedMotion ? (
          <span className="landing-primary flex size-11 shrink-0 items-center justify-center rounded-full">
            <Headphones className="size-5" aria-hidden="true" />
          </span>
        ) : (
          <PreviewControl
            label="l’aperçu audio"
            paused={playback.paused}
            finished={playback.finished}
            onClick={playback.toggle}
          />
        )}
        <div className="min-w-0">
          <p className="text-sm font-bold">Compréhension orale</p>
          <p className="text-xs text-muted-foreground">
            Aperçu silencieux · Section B
          </p>
        </div>
      </div>
      <div
        ref={waveform}
        className="landing-playback-wave relative h-9 overflow-hidden"
        data-reduced-motion={playback.reducedMotion}
        aria-hidden="true"
      >
        <div className="landing-playback-track">{listeningBars}</div>
        <div className="landing-playback-reveal">
          <div className="landing-playback-track landing-playback-track-played">
            {listeningBars}
          </div>
          <span className="landing-playback-head" />
        </div>
      </div>
      <div
        className="flex justify-between text-xs font-semibold tabular-nums"
        aria-hidden="true"
      >
        <span className="text-primary-text">
          {formatExcerptTime(elapsedSeconds)}
        </span>
        <span className="text-muted-foreground">
          {formatExcerptTime(listeningDuration)}
        </span>
      </div>
    </div>
  );
}

function speakingTurn(elapsedSeconds: number) {
  if (elapsedSeconds < 7) return "coach";
  if (elapsedSeconds < 8) return "handoff";
  return "learner";
}

const speakingLabels = {
  coach: "Le coach IA parle",
  handoff: "Passage de parole",
  learner: "L’apprenant répond",
  idle: "Aperçu de la prise de parole",
  paused: "Aperçu en pause",
  finished: "Aperçu terminé",
};

export function SpeakingActivityPreview() {
  const ref = useRef<HTMLDivElement>(null);
  const playback = usePreviewPlayback(ref, speakingDuration);
  let turn: keyof typeof speakingLabels = "idle";
  if (playback.running) turn = speakingTurn(playback.elapsedSeconds);
  if (playback.paused) turn = "paused";
  if (playback.finished) turn = "finished";
  const orbState =
    turn === "coach" ? "speaking" : turn === "learner" ? "listening" : "idle";

  return (
    <div
      ref={ref}
      className="landing-instructor-item relative grid w-full justify-items-center gap-1 rounded-2xl px-3 pb-4"
    >
      <div aria-hidden="true">
        <ParticlesOrb state={orbState} size={128} animate={playback.running} />
      </div>
      <p className="text-center text-sm font-bold">{speakingLabels[turn]}</p>
      {!playback.reducedMotion && (
        <div className="absolute top-3 right-3">
          <PreviewControl
            label="l’aperçu de l’oral"
            paused={playback.paused}
            finished={playback.finished}
            onClick={playback.toggle}
          />
        </div>
      )}
    </div>
  );
}
