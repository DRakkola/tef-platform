import { BookOpen, Headphones, Mic, PenLine } from "lucide-react";

export const modalityPresentation: Record<
  string,
  { icon: typeof BookOpen; short: string }
> = {
  reading: { icon: BookOpen, short: "Lire" },
  listening: { icon: Headphones, short: "Écouter" },
  writing: { icon: PenLine, short: "Écrire" },
  speaking: { icon: Mic, short: "Parler" },
};
