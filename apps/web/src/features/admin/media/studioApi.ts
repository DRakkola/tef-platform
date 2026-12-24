import { z } from "zod";
import { apiClient } from "@/core/api";
import { getApiUrl } from "@/core/config";
import { audioJobSchema } from "./listeningApi";
import {
  assignDialogueTurnIds,
  dialogueTurnSchema,
  parseDialogue,
} from "./listeningTranscript";

export const backgrounds: Record<string, string> = {
  none: "Aucune",
  cafe: "Café",
  keyboard: "Clavier",
  street: "Rue",
};
const root = "/admin/content/studio";
export const cueGroups = {
  "Rires et amusement": [
    "<laugh>",
    "<chuckle>",
    "<giggle>",
    "<snicker>",
    "<cackle>",
    "<cheer>",
  ],
  "Respiration et soupirs": [
    "<breath>",
    "<heavy breath>",
    "<exhales>",
    "<sigh>",
    "<pant>",
    "<yawn>",
    "<phew>",
  ],
  "Choc, douleur et détresse": [
    "<gasp>",
    "<cry>",
    "<sob>",
    "<whimper>",
    "<groan>",
    "<moan>",
    "<scream>",
    "<shout>",
    "<shriek>",
  ],
  "Frustration et réactions": [
    "<argh>",
    "<grr>",
    "<growl>",
    "<grunt>",
    "<hiss>",
    "<pff>",
    "<snort>",
    "<tsk>",
  ],
  "Gorge et bouche": ["<cough>", "<sneeze>", "<throat-clearing>", "<whispers>"],
  Pauses: ["<short pause>", "<long pause>"],
} as const;
export const legacyCues = [
  "Pause courte",
  "Pause longue",
  "Inspiration",
  "Soupir",
  "Rire",
  "Euh…",
  "Eh bien…",
  "Alors…",
] as const;
export const moods = [
  "Conversationnel",
  "Motivé",
  "Pessimiste",
  "Neutre",
  "Hésitant",
  "Déçu",
  "Rassurant",
  "Chaleureux",
  "Professionnel",
  "Impatient",
  "Enthousiaste",
  "Ironique",
  "Surpris",
  "Journalistique",
  "Pédagogique",
  "Inquiet",
  "Sarcastique",
  "Humoristique",
  "Caricatural",
  "Optimiste",
  "Détendu",
  "Spontané",
  "Agacé",
  "Frustré",
  "Autoritaire",
  "Diplomatique",
  "Nerveux",
  "Triste",
  "Soulagé",
  "Publicitaire",
  "Documentaire",
  "Annonce publique",
];
export const effects = [
  "Studio",
  "Téléphone",
  "Smartphone",
  "Message vocal",
  "Radio",
  "Haut-parleur",
  "Interphone",
  "Écho",
  "Grande salle",
  "Visioconférence",
];
const percent = z.number().int().min(0).max(100);
const ambience = z.object({
  source: z.union([z.enum(["none", "cafe", "street", "keyboard"]), z.uuid()]),
  volume: percent,
  duck: z.boolean(),
});
const cue = z.object({
  label: z.union([z.enum(Object.values(cueGroups).flat()), z.enum(legacyCues)]),
  manual: z.boolean(),
  pos: z.number().int().nonnegative(),
});
const delivery = z.object({
  mood: z.string(),
  strength: z.string(),
  note: z.string().max(450),
});
const speaker = z.object({
  name: z.string().trim().min(1).max(100),
  voice: z.string().min(1),
  delivery,
  pace: z.string(),
  speech_register: z.string(),
  effect: z.string(),
  intensity: percent,
  ambience,
});
const line = dialogueTurnSchema.extend({
  text: z
    .string()
    .trim()
    .min(1)
    .max(12000)
    .regex(/^[^<>]+$/),
  cues: z.array(cue).max(64),
  removed: z.array(cue).max(64),
  override: delivery.nullable(),
});
const script = z.object({
  cast: z.array(speaker).min(1).max(6),
  lines: z.array(line).min(1).max(40),
  ambience,
});
const design = z.object({
  gender: z.string(),
  age: z.string(),
  accent: z.string(),
  pitch: z.string(),
  tone: z.string(),
  base: z.string().nullable(),
  description: z.string().max(500),
});
const url = z.url({ protocol: /^https?$/ });
const timing = z.object({
  turn_id: z.string(),
  text: z.string(),
  duration: z.number().nonnegative(),
  starts: z.array(z.number().nonnegative()),
});
export type TurnTiming = z.infer<typeof timing>;
const view = z.object({
  timings: z.record(z.string(), timing).default({}),
  approved_timings: z.array(timing).default([]),
  sample_timing: timing.nullable().default(null),
  title: z.string(),
  script,
  revision: z.number(),
  version: z.number(),
  preview: url.nullable(),
  preview_version: z.number().int().positive().nullable().default(null),
  preview_generated_at: z.string().nullable().default(null),
  approved_id: z.string().nullable(),
  approved_text: z.string(),
  takes: z.record(z.string(), url),
  enabled: z.boolean(),
  needs_conversion: z.boolean(),
  job_id: z.string().nullable(),
  peaks: z.array(z.number()),
  pending: z.array(z.string()),
  sample: url.nullable(),
  voices: z.array(
    z.object({
      id: z.string(),
      sample: url.nullable(),
      expires: z.string(),
      design,
    }),
  ),
});
const voice = z.object({
  id: z.string(),
  name: z.string(),
  age: z.number().nullable(),
  accent: z.string(),
  tone: z.string().nullable(),
  pitch: z.string(),
  gender: z.string(),
  sample: z.boolean(),
  featured: z.boolean(),
});
export type Studio = z.infer<typeof view>;
export type Script = z.infer<typeof script>;
export type Line = z.infer<typeof line>;
export type Speaker = z.infer<typeof speaker>;
export type Delivery = z.infer<typeof delivery>;
export type Ambience = z.infer<typeof ambience>;
export type Voice = z.infer<typeof voice>;
export type Design = z.infer<typeof design>;
export type Action = {
  mode: "smart" | "full" | "line" | "design" | "sample" | "tags" | "reset";
  turn_ids?: string[];
  voice?: string;
  design?: Design;
  convert?: boolean;
};
export const sampleUrl = (name: string) =>
  getApiUrl(root + "/samples/" + encodeURIComponent(name));
export async function loadVoices() {
  const result: Voice[] = [];
  for (let page = 1; page <= 10; page++) {
    const data = z
      .object({ items: z.array(voice), total: z.number() })
      .parse(await apiClient(root + "/voices?page_size=100&page=" + page));
    result.push(...data.items);
    if (result.length >= data.total || !data.items.length) break;
  }
  return result;
}
export async function getStudio(id: string) {
  return view.parse(await apiClient(root + "/" + id));
}
const rev = (state: Studio) => ({
  revision: state.revision,
  version: state.version,
});
export async function saveStudio(id: string, state: Studio, draft: Script) {
  return view.parse(
    await apiClient(root + "/" + id, {
      method: "PUT",
      body: JSON.stringify({ ...rev(state), script: script.parse(draft) }),
    }),
  );
}
export async function requestJob(id: string, state: Studio, action: Action) {
  return audioJobSchema.parse(
    await apiClient(root + "/" + id + "/jobs", {
      method: "POST",
      body: JSON.stringify({
        ...rev(state),
        ...action,
        design: action.design ? design.parse(action.design) : undefined,
      }),
    }),
  );
}
export async function approveStudio(id: string, state: Studio) {
  return view.parse(
    await apiClient(root + "/" + id + "/approve", {
      method: "POST",
      body: JSON.stringify(rev(state)),
    }),
  );
}
export const words = (s: string) => s.trim().split(/\s+/);
export const isSpokenCue = (label: string) =>
  ["Euh…", "Eh bien…", "Alors…"].includes(label);
export function spoken(l: Line) {
  if (!l.cues.length) return l.text;
  const w = words(l.text);
  for (const c of [...l.cues].sort((a, b) => b.pos - a.pos))
    if (isSpokenCue(c.label)) w.splice(c.pos, 0, c.label);
  return w.join(" ");
}
export function applyText(
  raw: string,
  previous: Script,
  mono: boolean,
  voices: Voice[],
) {
  const input = raw.trim();
  if (!input || input.length > 16000 || /[<>]/.test(input))
    throw Error("Vérifiez le texte et retirez les chevrons.");
  const parsed = mono
    ? {
        turns: [
          {
            speaker:
              previous.lines.length === 1
                ? previous.lines[0].speaker
                : "Narrateur",
            text: input,
          },
        ],
      }
    : parseDialogue(input);
  if ("error" in parsed) throw Error(parsed.error);
  const retag: string[] = [];
  const lines: Line[] = assignDialogueTurnIds(parsed.turns, previous.lines).map(
    (turn) => {
      const prior = previous.lines.find((x) => x.turn_id === turn.turn_id);
      const empty = { ...turn, cues: [], removed: [], override: null };
      if (!prior) return empty;
      if (prior.text === turn.text) return prior;
      const before = words(prior.text),
        after = words(turn.text);
      // Use the nearest matching boundary, including when a word occurs twice.
      const shift = (c: Line["cues"][number]) => {
        if (!c.pos) return c;
        if (c.pos === before.length) return { ...c, pos: after.length };
        let pos = -1,
          best = Infinity;
        for (let at = 0; at <= after.length; at++) {
          const left = before[c.pos - 1] === after[at - 1];
          const right = before[c.pos] === after[at];
          if (!left && !right) continue;
          const distance = Math.abs(at - c.pos) + (left && right ? 0 : 1);
          if (distance < best) {
            pos = at;
            best = distance;
          }
        }
        return { ...c, pos };
      };
      const shifted = prior.cues.map(shift);
      const rewrite =
        shifted.some((c) => c.pos < 0) ||
        before.filter((w) => after.includes(w)).length <
          Math.max(after.length, before.length) * 0.45;
      if (rewrite) {
        retag.push(turn.turn_id);
        return { ...empty, override: prior.override };
      }
      return {
        ...prior,
        ...turn,
        cues: shifted,
        removed: prior.removed.map(shift).filter((c) => c.pos >= 0),
      };
    },
  );
  const cast = [...new Set(lines.map((x) => x.speaker))].map(
    (name, i) =>
      previous.cast.find((p) => p.name === name) ?? {
        ...previous.cast[0],
        name,
        voice: voices[i]?.id ?? previous.cast[0].voice,
      },
  );
  const validated = script.parse({ ...previous, cast, lines });
  // Preserve untouched blocks (including their tag selections) across raw edits.
  validated.lines = validated.lines.map((line, index) =>
    previous.lines.includes(lines[index]) ? lines[index] : line,
  );
  return { script: validated, retag };
}
