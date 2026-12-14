import { useEffect, useRef, useState, type RefObject } from "react";
import { Pause, Play, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ParticlesOrb } from "@/registry/orbe/particles-orb/particles-orb";

const speakingDuration = 16;
const motionQuery = "(prefers-reduced-motion: reduce)";
function usePreviewPlayback(
  ref: RefObject<HTMLDivElement | null>,
  duration: number,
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

      const wholeSecond = Math.floor(seconds);
      if (wholeSecond !== lastSecond) {
        lastSecond = wholeSecond;
        setElapsedSeconds(wholeSecond);
      }
      if (seconds < duration) frame = requestAnimationFrame(tick);
    }

    return () => cancelAnimationFrame(frame);
  }, [duration, running]);

  function toggle() {
    if (finished) {
      position.current = 0;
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
      className="public-primary size-11 rounded-full"
      aria-label={`${action} ${label}`}
      onClick={onClick}
    >
      <Icon className="size-4" aria-hidden="true" />
    </Button>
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
