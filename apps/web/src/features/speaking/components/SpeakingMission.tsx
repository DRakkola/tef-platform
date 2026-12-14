import { useState } from "react";
import { ArrowRight, ChevronDown, FileText } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import type { SpeakingSection, SpeakingSession } from "../types";

export function SpeakingMission({
  session,
  section,
  advance,
  busy,
  timed,
}: {
  session: SpeakingSession;
  section: SpeakingSection | null;
  advance?: () => void;
  busy: boolean;
  timed: boolean;
}) {
  const [open, setOpen] = useState(false);
  const sectionB = section?.section_type === "section_b";
  const objective =
    section?.description ||
    (sectionB
      ? "Présentez la proposition à votre ami et répondez à ses objections pour le convaincre."
      : section
        ? "Posez une dizaine de questions formelles pour obtenir des renseignements sur l’annonce."
        : "Échangez en français avec votre interlocuteur et développez vos réponses.");
  const document = section?.prompt_context && (
    <div className="space-y-3 rounded-2xl border bg-surface-muted p-4">
      <h3 className="flex items-center gap-2 font-semibold">
        <FileText className="size-4" aria-hidden="true" />
        Document
      </h3>
      {section.image_url && (
        <img
          src={section.image_url}
          alt={section.topic ?? session.topic}
          referrerPolicy="no-referrer"
          className="max-h-64 w-full object-contain"
        />
      )}
      <p className="whitespace-pre-wrap text-sm leading-relaxed">
        {section.prompt_context}
      </p>
    </div>
  );
  return (
    <section
      aria-label="Votre mission"
      className="flex min-w-0 flex-col gap-2 border-b p-4 [overflow-wrap:anywhere] sm:p-6 lg:gap-5 lg:overflow-y-auto lg:border-r lg:border-b-0 lg:p-8"
    >
      <div className="flex flex-wrap items-center gap-2">
        {section && timed && (
          <Badge variant="outline" className="bg-accent text-primary-text">
            {sectionB
              ? "Section B · Conviction (10 min)"
              : "Section A · Renseignements (5 min)"}
          </Badge>
        )}
        <Badge variant="outline">Niveau {session.level}</Badge>
      </div>
      <h2 className="text-xl font-bold tracking-tight sm:text-2xl">
        {section?.topic || session.topic}
      </h2>
      <div className="space-y-1 text-sm leading-normal sm:space-y-2 sm:leading-relaxed">
        <h3 className="sr-only font-semibold lg:not-sr-only">Votre mission</h3>
        <p>{objective}</p>
        {section && session.voice_mode !== "free" && (
          <p className="font-medium text-primary-text">
            {sectionB ? "Tutoiement amical" : "Vouvoiement formel"}
          </p>
        )}
      </div>
      {document && <div className="hidden lg:block">{document}</div>}
      <Collapsible
        open={open}
        onOpenChange={setOpen}
        className={advance ? "lg:mt-auto" : "lg:hidden"}
      >
        <div className="flex flex-wrap gap-2">
          {document && (
            <CollapsibleTrigger asChild>
              <Button
                variant="outline"
                className="min-h-11 flex-1 justify-between px-3 text-xs sm:text-sm lg:hidden"
              >
                {open ? "Masquer le document" : "Voir le document"}
                <ChevronDown
                  className={open ? "rotate-180" : ""}
                  aria-hidden="true"
                />
              </Button>
            </CollapsibleTrigger>
          )}
          {advance && (
            <Button
              variant="outline"
              aria-label="Passer à la Section B"
              className="min-h-11 gap-1 px-3 text-xs sm:text-sm"
              onClick={advance}
              disabled={busy}
            >
              <span className="hidden sm:inline">Passer à la</span> Section B{" "}
              <ArrowRight aria-hidden="true" />
            </Button>
          )}
        </div>
        {document && (
          <CollapsibleContent className="pt-3 lg:hidden">
            {document}
          </CollapsibleContent>
        )}
      </Collapsible>
    </section>
  );
}
