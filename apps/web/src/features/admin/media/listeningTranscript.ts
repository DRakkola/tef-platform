import { z } from "zod";

export const dialogueTurnSchema = z.object({
  turn_id: z.string().min(1),
  speaker: z.string(),
  text: z.string(),
});
export type DialogueTurn = z.infer<typeof dialogueTurnSchema>;
type DialogueLine = Pick<DialogueTurn, "speaker" | "text">;

export const transcriptFields = z.object({
  format: z.enum(["monologue", "dialogue"]),
  transcript: z.string(),
  dialogue: z.string(),
});

export function parseDialogue(value: string): { turns: DialogueLine[] } | { error: string } {
  const entries: (DialogueLine & { lineNumber: number })[] = [];
  const lines = value.split(/\r\n?|\n/);
  for (const [index, line] of lines.entries()) {
    const previous = entries.at(-1);
    const indent = /^( {2}|\t)/.exec(line);
    if (previous && indent) {
      previous.text += "\n" + line.slice(indent[0].length);
      continue;
    }
    if (!line.trim()) continue;

    const lineNumber = index + 1;
    const match = /^[ \t]*("(?:\\.|[^"\\])*"|[^:]+):[ \t]?(.*)$/.exec(line);
    if (!match) {
      if (previous && !previous.text) {
        previous.text = line.trim();
        continue;
      }
      return { error: "Ligne " + lineNumber + " — utilisez le format « Nom : réplique »." };
    }

    let speaker = match[1].trim();
    if (speaker.startsWith('"')) {
      try {
        speaker = (JSON.parse(speaker) as string).trim();
      } catch {
        return { error: "Ligne " + lineNumber + " — vérifiez les guillemets du nom." };
      }
    }
    if (!speaker || [...speaker].length > 100) {
      return { error: "Ligne " + lineNumber + " — indiquez un nom de 1 à 100 caractères." };
    }
    entries.push({ speaker, text: match[2], lineNumber });
  }

  const empty = entries.find(({ text }) => !text.trim());
  if (empty) return { error: "Ligne " + empty.lineNumber + " — ajoutez le texte de la réplique." };
  if (entries.length < 2) return { error: "Ajoutez au moins deux répliques." };
  if (entries.length > 40) return { error: "Limite de 40 répliques." };
  if (new Set(entries.map(({ speaker }) => speaker)).size > 6) {
    return { error: "Limite de six intervenants." };
  }
  if ([...entries.map(({ text }) => text).join("\n")].length > 12_000) {
    return { error: "Limite de 12 000 caractères pour le dialogue." };
  }
  return { turns: entries.map(({ speaker, text }) => ({ speaker, text })) };
}

export function formatDialogue(turns: readonly DialogueLine[]) {
  return turns.map(({ speaker, text }) => {
    const label = /[:\r\n]|^"/.test(speaker) ? JSON.stringify(speaker) : speaker;
    return label + ": " + text.replace(/\r\n?|\n/g, "\n  ");
  }).join("\n");
}

export function assignDialogueTurnIds(
  turns: readonly DialogueLine[],
  previous: readonly DialogueTurn[] = [],
): DialogueTurn[] {
  const available = new Set(previous);
  const matches = turns.map((turn) => {
    const exact = [...available].find(
      (saved) => saved.speaker === turn.speaker && saved.text.replace(/\r\n?/g, "\n") === turn.text,
    );
    if (exact) available.delete(exact);
    return exact;
  });

  return turns.map((turn, index) => {
    const exact = matches[index];
    if (exact) return exact;
    // Reserve unchanged turns before matching edited text to its original position.
    const prior = previous[index];
    if (prior?.speaker === turn.speaker && available.delete(prior)) {
      return { ...turn, turn_id: prior.turn_id };
    }
    return { ...turn, turn_id: "TURN_" + crypto.randomUUID() };
  });
}

export function validateTranscript<T extends z.infer<typeof transcriptFields>>(
  values: T,
  context: z.RefinementCtx,
) {
  if (values.format === "dialogue") {
    const result = parseDialogue(values.dialogue);
    if ("turns" in result) return { ...values, turns: result.turns };
    context.addIssue({ code: "custom", path: ["dialogue"], message: result.error });
    return z.NEVER;
  }
  const { transcript } = values;
  if (!transcript.trim() || [...transcript].length > 12_000) {
    context.addIssue({
      code: "custom",
      path: ["transcript"],
      message: transcript.trim() ? "Limite de 12 000 caractères." : "Renseignez le transcript.",
    });
    return z.NEVER;
  }
  return { ...values, turns: null };
}
