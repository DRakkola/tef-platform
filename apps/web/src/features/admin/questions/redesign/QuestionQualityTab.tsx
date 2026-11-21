import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { apiClient } from "@/core/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Collapsible,
  CollapsibleTrigger,
  CollapsibleContent,
} from "@/components/ui/collapsible";
import { BankError } from "../bank/BankFeedback";
import { flagLabels } from "../bank/DiagnosticProposal";
import { targetingProblems, weightingModel } from "../bank/skillTagging";
import type { QuestionItem, QuestionValidationResult } from "../../types";

function issueView(field?: string | null) {
  if (field?.includes("skill") || field?.includes("taxonomy"))
    return "metadata";
  if (
    field &&
    [
      "level",
      "target_cefr",
      "difficulty",
      "task_type_id",
      "points",
      "penalty_points",
      "cognitive_complexity",
    ].includes(field)
  )
    return "settings";
  return "editor";
}

export function QuestionQualityTab({
  question,
  report,
  isDirty,
  isValidating,
  onValidate,
  onNavigate,
}: {
  question: Partial<QuestionItem>;
  report: QuestionValidationResult | null;
  isDirty: boolean;
  isValidating: boolean;
  onValidate: () => void;
  onNavigate: (view: string) => void;
}) {
  const source = useQuery({
    queryKey: ["diagnostic-source-flags", question.id, question.version],
    queryFn: async () =>
      z
        .object({ flags: z.array(z.string()) })
        .parse(
          await apiClient<unknown>(
            `/admin/taxonomy/questions/${question.id}/proposal`,
          ),
        ),
    enabled: Boolean(
      question.id &&
      question.external_id?.startsWith("USR:CE:001:Q:") &&
      question.bank_payload,
    ),
    retry: false,
  });
  const tags = question.skill_tags || [];
  const diagnostic =
    tags.length > 0 &&
    tags.every((t) => t.context?.weighting_model === weightingModel);
  const skillsReady =
    diagnostic &&
    !targetingProblems(tags).length &&
    tags.every((t) => t.context?.basis === "REVIEWED");
  const flags = [
    ...new Set(
      (source.data?.flags || []).map(
        (flag) => flagLabels[flag.split(":")[0]!] || flag,
      ),
    ),
  ];
  const issues = report?.issues || [];
  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <Card className="rounded-2xl shadow-none">
        <CardHeader>
          <CardTitle className="text-xl">Vérifier avant publication</CardTitle>
          <CardDescription>
            Les contrôles automatiques repèrent les problèmes de structure. La
            justesse des réponses et l’intérêt pédagogique demandent une
            relecture.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="divide-y rounded-xl border">
            {[
              {
                title: "Énoncé et réponses",
                detail: "Relire la consigne, le corrigé et les distracteurs.",
                view: "editor",
                action: "Relire la question",
              },
              {
                title: "Compétences évaluées",
                detail: skillsReady
                  ? `${tags.length} compétence(s) confirmée(s), répartition de 100 %.`
                  : "Vérifier les compétences, leur importance et leur justification.",
                view: "metadata",
                action: "Vérifier les compétences",
              },
              {
                title: "Rendu élève",
                detail:
                  "Vérifier le document et les réponses tels que l’élève les verra.",
                view: "simulator",
                action: "Ouvrir l’aperçu",
              },
            ].map((row) => (
              <div
                key={row.view}
                className="flex flex-wrap items-center justify-between gap-3 p-4"
              >
                <div className="min-w-0 space-y-1">
                  <p className="text-sm font-medium">{row.title}</p>
                  <p className="text-sm text-muted-foreground">{row.detail}</p>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  className="min-h-11"
                  onClick={() => onNavigate(row.view)}
                >
                  {row.action}
                </Button>
              </div>
            ))}
          </div>
          {isDirty && (
            <Alert>
              <AlertTitle>Modifications à enregistrer</AlertTitle>
              <AlertDescription>
                L’audit vérifie la version enregistrée. Enregistrez vos
                modifications pour obtenir un résultat à jour.
              </AlertDescription>
            </Alert>
          )}
          {source.isError && (
            <BankError
              error={source.error}
              onRetry={() => void source.refetch()}
            />
          )}
          {flags.length > 0 && (
            <Alert>
              <AlertTitle>Points à vérifier dans la source</AlertTitle>
              <AlertDescription>
                {flags.map((flag) => (
                  <p key={flag}>{flag}</p>
                ))}
              </AlertDescription>
            </Alert>
          )}
        </CardContent>
        <CardFooter className="flex-wrap justify-between gap-3">
          <p className="text-sm text-muted-foreground">
            {report
              ? `${issues.filter((i) => i.severity === "blocking").length} blocage(s) · ${issues.filter((i) => i.severity === "warning").length} avertissement(s)`
              : "Aucun audit lancé dans cette session."}
          </p>
          <Button
            type="button"
            className="min-h-11"
            disabled={!question.id || isDirty || isValidating}
            onClick={onValidate}
          >
            {isValidating ? "Vérification…" : "Lancer les contrôles"}
          </Button>
        </CardFooter>
      </Card>
      {report && (
        <Card className="rounded-2xl shadow-none">
          <CardHeader>
            <CardTitle>Résultat des contrôles</CardTitle>
            <CardDescription>
              {report.is_valid
                ? "Aucun problème bloquant détecté par le moteur automatique."
                : "Corrigez les problèmes signalés, puis relancez les contrôles."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {issues.length === 0 && (
              <Alert>
                <AlertTitle>Contrôles automatiques réussis</AlertTitle>
                <AlertDescription>
                  La relecture éditoriale reste nécessaire avant publication.
                </AlertDescription>
              </Alert>
            )}
            {issues.map((issue, i) => (
              <Alert
                key={`${issue.code}-${i}`}
                variant={
                  issue.severity === "blocking" ? "destructive" : "default"
                }
              >
                <AlertTitle className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline">
                    {issue.severity === "blocking"
                      ? "À corriger"
                      : issue.severity === "warning"
                        ? "À vérifier"
                        : "Information"}
                  </Badge>
                  {issue.message}
                </AlertTitle>
                <AlertDescription className="mt-3 space-y-2">
                  <Button
                    type="button"
                    variant="outline"
                    className="min-h-11"
                    onClick={() => onNavigate(issueView(issue.field))}
                  >
                    Ouvrir la rubrique concernée
                  </Button>
                  <Collapsible>
                    <CollapsibleTrigger asChild>
                      <Button
                        type="button"
                        variant="ghost"
                        className="min-h-11"
                      >
                        Détail technique
                      </Button>
                    </CollapsibleTrigger>
                    <CollapsibleContent className="break-all font-mono text-xs">
                      {issue.code}
                      {issue.field ? ` · ${issue.field}` : ""}
                    </CollapsibleContent>
                  </Collapsible>
                </AlertDescription>
              </Alert>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
