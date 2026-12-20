import { words, type TurnTiming } from "./studioApi";

type Clock = { time: number; duration: number };

export function untimedTurn(
  line: Pick<TurnTiming, "turn_id" | "text">,
): TurnTiming {
  return { turn_id: line.turn_id, text: line.text, duration: 0, starts: [] };
}

// A recording created before timing metadata was available uses text lengths
// for relative timing. Always use the transcript belonging to the recording.
export function followRecording(timeline: TurnTiming[], clock: Clock) {
  const measured = timeline.every((t) => t.duration > 0);
  const lengths = timeline.map((t) => (measured ? t.duration : t.text.length));
  const total = lengths.reduce((a, b) => a + b, 0);
  let position = (clock.time / clock.duration) * total;
  for (const [index, turn] of timeline.entries()) {
    const length = lengths[index];
    if (position < length) {
      const word =
        measured && turn.starts.length
          ? turn.starts.findLastIndex((start) => start <= position)
          : Math.floor((position / length) * words(turn.text).length);
      return { turn: turn.turn_id, text: turn.text, word };
    }
    position -= length;
  }
  return null;
}
