import { useNavigate } from "react-router-dom";
import { CheckCircle2, RotateCcw, LayoutDashboard } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import type { SpeakingEvaluation } from "../types";

export interface SpeakingSessionCompleteProps {
  detailed?: boolean;
  evaluation?: SpeakingEvaluation | null;
  isExpired?: boolean;
  onRestart?: () => void;
  simulation?: boolean;
}

const criteria = [
  ["fluency", "Aisance"],
  ["vocabulary", "Vocabulaire"],
  ["grammar", "Grammaire"],
  ["coherence", "Cohérence"],
  ["pronunciation", "Prononciation"],
] as const;
const feedback = [
  ["strengths", "Points forts"],
  ["weaknesses", "À améliorer"],
  ["recommendations", "Pour progresser"],
] as const;

export function SpeakingSessionComplete({
  evaluation,
  detailed,
  isExpired = false,
  onRestart,
  simulation,
}: SpeakingSessionCompleteProps) {
  const navigate = useNavigate();
  return (
    <Card className="mx-auto w-full max-w-2xl rounded-3xl">
      <CardHeader className="items-center gap-3 text-center">
        <CheckCircle2 aria-hidden="true" className="size-9 text-success" />
        <CardTitle as="h2" className="text-xl sm:text-2xl">
          {isExpired
            ? "Temps écoulé · Entretien terminé"
            : "Session terminée avec succès"}
        </CardTitle>
        <CardDescription role="status">
          {evaluation
            ? "Voici votre bilan d’expression orale."
            : "Retrouvez le suivi de votre évaluation ci-dessous."}
        </CardDescription>
      </CardHeader>
      {evaluation && (
        <CardContent className="space-y-6 [overflow-wrap:anywhere]">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-surface-muted p-4">
            <div>
              <h3 className="text-sm font-medium">Niveau estimé</h3>
              <p className="text-3xl font-extrabold text-primary-text">
                {evaluation.estimated_level}
              </p>
            </div>
            <div className="sm:text-right">
              <p className="text-xl font-semibold tabular-nums">
                {evaluation.overall_score == null
                  ? "Non évalué"
                  : Math.round(evaluation.overall_score) + "/100"}
              </p>
              <p className="text-xs text-muted-foreground">
                Score indicatif · Non officiel TEF
              </p>
            </div>
          </div>
          {!detailed && (
            <>
              <div className="space-y-3">
                {criteria.map(([key, label]) => (
                  <div
                    key={key}
                    className="grid grid-cols-[7rem_1fr_3rem] items-center gap-2 text-sm"
                  >
                    <span>{label}</span>
                    <Progress
                      aria-label={label}
                      value={Math.round(evaluation[key])}
                    />
                    <span className="text-right font-semibold tabular-nums">
                      {Math.round(evaluation[key])}%
                    </span>
                  </div>
                ))}
              </div>
              {feedback.map(
                ([key, label]) =>
                  evaluation[key]?.length > 0 && (
                    <section key={key} className="space-y-2 border-t pt-4">
                      <h3 className="font-semibold">{label}</h3>
                      <ul className="list-disc space-y-1 pl-5 text-sm leading-relaxed text-muted-foreground marker:text-primary">
                        {evaluation[key].map((item, i) => (
                          <li key={i}>{item}</li>
                        ))}
                      </ul>
                    </section>
                  ),
              )}
              {evaluation.detailed_feedback && (
                <section className="space-y-2 rounded-2xl bg-surface-muted p-4 text-sm leading-relaxed">
                  <h3 className="font-semibold">Commentaire de l’évaluateur</h3>
                  <p className="whitespace-pre-wrap">
                    {evaluation.detailed_feedback}
                  </p>
                </section>
              )}
            </>
          )}
        </CardContent>
      )}
      <CardFooter className="flex-col gap-3 sm:flex-row sm:justify-between">
        <Button
          size="xl"
          className="w-full sm:w-auto"
          onClick={onRestart ?? (() => navigate("/speaking"))}
        >
          <RotateCcw aria-hidden="true" />
          {simulation ? "Retour à la simulation" : "Nouvelle séance"}
        </Button>
        <Button
          size="xl"
          variant="outline"
          className="w-full sm:w-auto"
          onClick={() => navigate("/dashboard")}
        >
          <LayoutDashboard aria-hidden="true" />
          Tableau de bord
        </Button>
      </CardFooter>
    </Card>
  );
}
