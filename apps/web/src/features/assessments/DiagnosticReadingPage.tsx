import { useCallback, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowRight, Check } from "lucide-react";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { AnswerGroup } from "./components/AnswerGroup";
import { QuestionDocuments } from "./components/QuestionDocuments";
import { diagnosticDate } from "./diagnosticContracts";
import { useDiagnosticAttempt } from "./useDiagnosticAttempt";
import { unitDocuments, visibleDiagnosticQuestions } from "./documentUnits";

export function DiagnosticReadingPage() {
  const { attemptId } = useParams<{ attemptId: string }>();
  const state = useDiagnosticAttempt(attemptId);
  const [selections, setSelections] = useState<Record<string, string>>({});
  const [readyQuestionId, setReadyQuestionId] = useState<string | null>(null);
  const visibleQuestions = visibleDiagnosticQuestions(
    state.question,
    state.questions,
  );
  const question = visibleQuestions[0] ?? state.question;
  const visibleQuestionId = question ? String(question.id) : null;
  const onDocumentReady = useCallback(
    (ready: boolean) => setReadyQuestionId(ready ? visibleQuestionId : null),
    [visibleQuestionId],
  );
  const busy =
    state.isLoading || state.isSubmittingAnswer || state.isSubmitting;
  const { documents, owners } = unitDocuments(visibleQuestions);
  const disabled =
    busy || Boolean(documents.length && readyQuestionId !== question?.id);
  const resultsPath = `/diagnostic/${attemptId}/results`;

  return (
    <main className="min-h-dvh bg-background px-4 py-6 sm:py-10">
      <div className="mx-auto max-w-4xl space-y-6">
        <nav
          aria-label="Navigation du diagnostic"
          className="flex items-center justify-between gap-4"
        >
          <Button asChild variant="ghost" className="min-h-11">
            <Link to="/diagnostic">Quitter et reprendre plus tard</Link>
          </Button>
          <span className="text-sm text-muted-foreground">
            Sans chronomètre
          </span>
        </nav>
        {state.terminal ? (
          <Card className="rounded-2xl border-0">
            <CardHeader>
              <CardTitle>Session de diagnostic expirée</CardTitle>
              <CardDescription>
                Cette session ne peut plus être reprise. Un diagnostic incomplet
                ne donne pas de niveau estimé.
              </CardDescription>
            </CardHeader>
            <CardFooter>
              <Button asChild className="min-h-11">
                <Link to="/diagnostic">Revenir au diagnostic</Link>
              </Button>
            </CardFooter>
          </Card>
        ) : state.completion ? (
          <Card className="mx-auto max-w-lg rounded-2xl border-0 shadow-sm">
            <CardHeader>
              <CardTitle className="text-2xl font-semibold">
                {state.completion.completed
                  ? "Diagnostic de niveau - Lecture terminé"
                  : "Diagnostic incomplet"}
              </CardTitle>
              <CardDescription>
                {!state.completion.completed
                  ? "Nous n’avons pas assez de réponses pour estimer votre niveau. Vous pouvez recommencer lorsque la banque est disponible."
                  : state.completion.results_require_account
                    ? "Créez un compte pour débloquer votre niveau estimé et les premières pistes de pratique."
                    : "Votre premier profil de lecture est prêt."}
              </CardDescription>
            </CardHeader>
            <CardFooter>
              <Button asChild className="min-h-11 w-full">
                <Link
                  to={state.completion.completed ? resultsPath : "/diagnostic"}
                >
                  {state.completion.completed
                    ? "Voir le résultat"
                    : "Revenir au diagnostic"}
                </Link>
              </Button>
            </CardFooter>
          </Card>
        ) : (
          <>
            {state.error && (
              <Alert variant="destructive">
                <AlertTitle>
                  {state.answerSaved
                    ? "Réponse sauvegardée, chargement interrompu"
                    : "Connexion interrompue"}
                </AlertTitle>
                <AlertDescription>
                  Vos réponses validées restent sauvegardées. Réessayez pour
                  continuer.
                </AlertDescription>
                <Button
                  variant="outline"
                  className="mt-3 min-h-11"
                  disabled={busy}
                  onClick={state.retry}
                >
                  Réessayer
                </Button>
              </Alert>
            )}
            {!question ? (
              state.error ? null : (
                <Skeleton
                  className="h-80 rounded-2xl"
                  aria-label={
                    state.finished
                      ? "Finalisation de votre diagnostic"
                      : "Chargement du diagnostic de lecture"
                  }
                />
              )
            ) : (
              <>
                <header className="space-y-3">
                  <h1 className="text-2xl font-semibold">
                    Diagnostic de lecture
                  </h1>
                  <p className="text-sm text-muted-foreground">
                    {visibleQuestions.length > 1
                      ? `Questions ${(state.orderIndex ?? 0) + 1} à ${(state.orderIndex ?? 0) + visibleQuestions.length}`
                      : `Question ${(state.orderIndex ?? 0) + 1}`}{" "}
                    · Entre {state.progress?.min_items} et{" "}
                    {state.progress?.max_items} questions au total
                  </p>
                  <Progress
                    value={
                      state.progress
                        ? (state.progress.answered_count /
                            state.progress.max_items) *
                          100
                        : 0
                    }
                    aria-label="Progression vers le maximum de questions"
                  />
                  {state.expiresAt && (
                    <p className="text-xs text-muted-foreground">
                      Session disponible jusqu’au{" "}
                      {diagnosticDate(state.expiresAt)}.
                    </p>
                  )}
                </header>
                <div
                  className={
                    documents.length
                      ? "grid items-start gap-6 lg:grid-cols-2"
                      : ""
                  }
                >
                  {documents.length > 0 && attemptId && (
                    <QuestionDocuments
                      key={question.id}
                      documents={documents}
                      documentOwners={owners}
                      attemptId={attemptId}
                      questionId={question.id}
                      onReady={onDocumentReady}
                    />
                  )}
                  <div className="space-y-6">
                    {question.group_instruction && (
                      <p className="text-sm leading-relaxed">
                        {question.group_instruction}
                      </p>
                    )}
                    {visibleQuestions.map((item) => {
                      const saved = Boolean(
                        state.savedAnswers[item.id] ||
                        state.savedQuestionId === item.id,
                      );
                      const selected =
                        state.savedAnswers[item.id] ||
                        selections[item.id] ||
                        null;
                      return (
                        <Card
                          key={item.id}
                          className="rounded-2xl border-0 shadow-sm"
                        >
                          <CardHeader>
                            <CardTitle className="whitespace-pre-wrap text-lg font-medium leading-relaxed">
                              {item.prompt}
                            </CardTitle>
                            {item.instructions && (
                              <CardDescription className="whitespace-pre-wrap">
                                {item.instructions}
                              </CardDescription>
                            )}
                          </CardHeader>
                          <CardContent>
                            <AnswerGroup
                              questionId={item.id}
                              prompt={item.prompt}
                              options={item.options}
                              selectedOptionId={selected}
                              onSelect={(optionId) =>
                                setSelections((previous) => ({
                                  ...previous,
                                  [item.id]: optionId,
                                }))
                              }
                              disabled={disabled || saved}
                              assetEndpoint={attemptId ? `/guest/diagnostic/attempts/${attemptId}/questions/${item.id}/assets` : undefined}
                            />
                          </CardContent>
                          <CardFooter className="flex flex-col items-stretch gap-3">
                            <p
                              role="status"
                              aria-live="polite"
                              className="flex items-center gap-2 text-xs text-muted-foreground"
                            >
                              {saved ? (
                                <>
                                  <Check className="size-4" />
                                  Réponse sauvegardée.
                                </>
                              ) : state.isSubmittingAnswer ? (
                                "Enregistrement…"
                              ) : (
                                "Une fois validée, votre réponse devient définitive."
                              )}
                            </p>
                            <Button
                              className="min-h-11 gap-2"
                              disabled={!selected || disabled || saved}
                              onClick={() =>
                                selected &&
                                state.answerQuestion(item.id, selected)
                              }
                            >
                              {state.isSubmittingAnswer
                                ? "Enregistrement…"
                                : saved
                                  ? "Réponse validée"
                                  : "Valider et continuer"}
                              <ArrowRight className="size-4" />
                            </Button>
                          </CardFooter>
                        </Card>
                      );
                    })}
                  </div>
                </div>
              </>
            )}
          </>
        )}
      </div>
    </main>
  );
}
