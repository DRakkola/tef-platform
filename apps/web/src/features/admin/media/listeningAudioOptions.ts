import { z } from "zod";

export const audioChoices = {
  voice_gender: {
    label: "Voix",
    options: [
      ["random", "Aléatoire"],
      ["male", "Masculine"],
      ["female", "Féminine"],
    ],
  },
  voice_age: {
    label: "Âge de la voix",
    options: [
      ["random", "Aléatoire"],
      ["young_adult", "Jeune adulte"],
      ["adult", "Adulte"],
      ["older_adult", "Personne âgée"],
    ],
  },
  accent: {
    label: "Accent",
    options: [
      ["random", "Aléatoire"],
      ["canadian", "Canadien (hors Québec)"],
      ["parisian", "Parisien"],
      ["marseille", "Marseillais"],
      ["quebec", "Québécois"],
      ["second_language", "Français langue seconde"],
      ["belgian", "Belge"],
      ["moroccan", "Marocain"],
    ],
  },
  tone: {
    label: "Ton",
    options: [
      ["neutral", "Neutre"],
      ["caricature", "Caricatural"],
      ["humorous", "Humoristique"],
      ["sarcastic", "Sarcastique"],
    ],
  },
  speech_register: {
    label: "Registre",
    options: [
      ["neutral", "Courant"],
      ["formal", "Formel"],
      ["informal", "Informel"],
    ],
  },
  pace: {
    label: "Débit",
    options: [
      ["natural", "Naturel"],
      ["fast", "Rapide"],
      ["very_fast", "Très rapide"],
    ],
  },
} as const;

export const audioOptionsSchema = z.object({
  voice_gender: z.enum(audioChoices.voice_gender.options.map(([value]) => value)),
  voice_age: z.enum(audioChoices.voice_age.options.map(([value]) => value)),
  accent: z.enum(audioChoices.accent.options.map(([value]) => value)),
  tone: z.enum(audioChoices.tone.options.map(([value]) => value)),
  speech_register: z.enum(audioChoices.speech_register.options.map(([value]) => value)),
  pace: z.enum(audioChoices.pace.options.map(([value]) => value)),
  oral_markers: z.boolean(),
});

export type AudioOptions = z.infer<typeof audioOptionsSchema>;

export const defaultAudioOptions: AudioOptions = {
  voice_gender: "random",
  voice_age: "random",
  accent: "random",
  tone: "neutral",
  speech_register: "neutral",
  pace: "natural",
  oral_markers: false,
};

export const audioProfileSchema = audioOptionsSchema.extend({
  first_language: z.enum(["espagnol", "portugais", "italien"]).nullable(),
});

export const audioChoiceEntries = Object.entries(audioChoices) as [
  keyof typeof audioChoices,
  (typeof audioChoices)[keyof typeof audioChoices],
][];
