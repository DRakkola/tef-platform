import { describe, it, expect } from "vitest";
import {
  applyText,
  spoken,
  type Script,
} from "@/features/admin/media/studioApi";
import { formatDialogue } from "@/features/admin/media/listeningTranscript";

function example(): Script {
  const ambience = { source: "none" as const, volume: 10, duck: true };
  return {
    ambience,
    cast: ["Ana", "Léa"].map((name) => ({
      name,
      voice: name,
      delivery: { mood: "Conversationnel", strength: "Modérée", note: "" },
      pace: "Naturel",
      speech_register: "Courant",
      effect: "Studio",
      intensity: 60,
      ambience,
    })),
    lines: [
      {
        turn_id: "A",
        speaker: "Ana",
        text: "Je pense que oui.",
        cues: [
          { label: "Euh…", pos: 0, manual: true },
          { label: "Pause courte", pos: 2, manual: true },
        ],
        override: null,
        removed: [],
      },
      {
        turn_id: "B",
        speaker: "Léa",
        text: "Très bien.",
        cues: [],
        override: null,
        removed: [],
      },
    ],
  };
}
describe("Studio audio", () => {
  it("retains spoken additions and silence tags separately from the raw words", () => {
    const original = example();
    const raw = formatDialogue(original.lines);
    expect(raw).not.toContain("Euh");
    const { script, retag } = applyText(
      raw.replace("pense", "crois"),
      original,
      false,
      [],
    );
    expect(retag).toEqual([]);
    expect(spoken(script.lines[0])).toBe("Euh… Je crois que oui.");
    expect(script.lines[0].cues).toEqual(original.lines[0].cues);
    expect(script.lines[1]).toBe(original.lines[1]);
  });
  it("keeps the same voice when a line moves", () => {
    const original = example();
    const { script } = applyText(
      formatDialogue([...original.lines].reverse()),
      original,
      false,
      [],
    );
    expect(script.cast[0]).toEqual(original.cast[1]);
    expect(script.lines[1]).toEqual(original.lines[0]);
  });
  it("retags only substantially rewritten lines", () => {
    const original = example();
    const { script, retag } = applyText(
      "Ana : Attendons demain.\nLéa : Très bien.",
      original,
      false,
      [],
    );
    expect(retag).toEqual(["A"]);
    expect(script.lines[0].cues).toEqual([]);
    expect(script.lines[1]).toEqual(original.lines[1]);
  });
  it("keeps the second occurrence of a repeated word anchored after a correction", () => {
    const original = example();
    original.lines[0].text = "Je pense que je préfère demain.";
    original.lines[0].cues = [{ label: "Soupir", manual: true, pos: 3 }];
    const { script } = applyText(
      formatDialogue(original.lines).replace("pense", "crois"),
      original,
      false,
      [],
    );
    expect(script.lines[0].cues[0].pos).toBe(3);
  });
  it("rejects speech model tags in the source", () => {
    expect(() => applyText("<sigh> Bonjour.", example(), true, [])).toThrow();
  });
});
