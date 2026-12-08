import { Check, ChevronDown, Lightbulb } from "lucide-react";
import type { z } from "zod";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";
import type { sessionSchema } from "./api";

interface QuickAnswerFeedbackProps {
  result: z.infer<typeof sessionSchema>["items"][number]["result"];
  skills: string[];
}

export function QuickAnswerFeedback({
  result,
  skills,
}: QuickAnswerFeedbackProps) {
  const correct = result?.is_correct === true;
  const Icon = correct ? Check : Lightbulb;
  const answer =
    result?.correct_answer || (correct ? result?.user_response : null);
  const correction = correct ? null : answer;
  const missedChoice = result && !correct ? result.user_response : null;
  const takeaway = result?.explanation || result?.distractor_rationale;
  const rationale = result?.explanation ? result.distractor_rationale : null;

  return (
    <Card
      role="region"
      aria-labelledby="quick-feedback-title"
      className="overflow-hidden rounded-3xl"
    >
      <CardHeader
        className={cn(
          "flex-row items-start gap-3 border-b p-4 sm:p-5",
          correct
            ? "border-success/20 bg-success/10"
            : result
              ? "border-warning/20 bg-warning/10"
              : "border-border bg-muted/40",
        )}
      >
        <Icon
          className={cn(
            "mt-0.5 size-5 shrink-0",
            correct
              ? "text-success"
              : result
                ? "text-warning"
                : "text-muted-foreground",
          )}
          aria-hidden="true"
        />
        <div className="min-w-0 space-y-1">
          <CardTitle id="quick-feedback-title" as="h3" className="leading-snug">
            {correct
              ? "Bonne réponse"
              : result
                ? "À revoir"
                : "Réponse enregistrée"}
          </CardTitle>
          {correct && answer && (
            <CardDescription className="text-sm leading-relaxed text-foreground">
              {answer}
            </CardDescription>
          )}
        </div>
      </CardHeader>
      {(correction || missedChoice || takeaway) && (
        <CardContent className="space-y-4 p-4 sm:p-5">
          {(correction || missedChoice) && (
            <dl className="space-y-2 text-sm">
              {correction && (
                <div className="rounded-xl bg-muted/45 p-3">
                  <dt className="flex items-center gap-1.5 font-semibold text-success">
                    <Check className="size-4 shrink-0" aria-hidden="true" />
                    Bonne réponse
                  </dt>
                  <dd className="mt-1 leading-relaxed font-medium text-foreground">
                    {correction}
                  </dd>
                </div>
              )}
              {missedChoice && (
                <div className="px-3 leading-relaxed text-muted-foreground">
                  <dt className="inline font-semibold text-foreground">
                    Votre choix
                  </dt>{" "}
                  <dd className="inline">· {missedChoice}</dd>
                </div>
              )}
            </dl>
          )}
          {takeaway && (
            <div className="space-y-1 border-s-2 border-primary/30 ps-3 text-sm leading-relaxed">
              <p className="font-semibold text-primary-text">À retenir</p>
              <p>{takeaway}</p>
            </div>
          )}
        </CardContent>
      )}
      {(rationale || skills.length > 0) && (
        <CardFooter className="border-t border-border px-4 py-1 sm:px-5 sm:py-1">
          <Collapsible className="w-full">
            <CollapsibleTrigger asChild>
              <Button
                variant="ghost"
                className="group min-h-11 w-full justify-between px-0 text-muted-foreground hover:bg-transparent hover:text-foreground"
              >
                Détails de la correction
                <ChevronDown
                  className="motion-safe:transition-transform group-data-[state=open]:rotate-180"
                  aria-hidden="true"
                />
              </Button>
            </CollapsibleTrigger>
            <CollapsibleContent className="space-y-3 pb-3 text-sm leading-relaxed text-muted-foreground">
              {rationale && (
                <div className="space-y-1">
                  <p className="font-semibold text-foreground">
                    Pourquoi ce choix ne convient pas
                  </p>
                  <p>{rationale}</p>
                </div>
              )}
              {skills.length > 0 && (
                <div>
                  <p className="font-semibold text-foreground">
                    {skills.length === 1
                      ? "Compétence travaillée"
                      : "Compétences travaillées"}
                  </p>
                  <ul className="mt-1 space-y-1">
                    {skills.map((skill) => (
                      <li key={skill}>{skill}</li>
                    ))}
                  </ul>
                </div>
              )}
            </CollapsibleContent>
          </Collapsible>
        </CardFooter>
      )}
    </Card>
  );
}
