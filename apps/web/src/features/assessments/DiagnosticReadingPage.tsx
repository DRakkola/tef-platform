import { useCallback, useEffect, useRef, useState } from "react";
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
import { cn } from "@/lib/utils";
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
  const visibleQuestionId = question?.id ?? null;
  const onDocumentReady = useCallback(
    (ready: boolean) => setReadyQuestionId(ready ? visibleQuestionId : null),
    [visibleQuestionId],
  );
  const busy =
    state.isLoading || state.isSubmittingAnswer || state.isSubmitting;
  const { documents, owners } = unitDocuments(visibleQuestions);
  const grouped = visibleQuestions.length > 1;
  const disabled =
    busy ||
    Boolean(state.error) ||
    Boolean(documents.length && readyQuestionId !== visibleQuestionId);
  const pendingQuestions = visibleQuestions.filter(
    (item) => !state.savedAnswers[item.id],
  );
  const canConfirm =
    pendingQuestions.length > 0 &&
    pendingQuestions.every((item) => selections[item.id]);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const previousQuestionId = useRef<string | null>(null);

  useEffect(() => {
    if (
      previousQuestionId.current &&
      previousQuestionId.current !== visibleQuestionId
    ) {
      headingRef.current?.focus();
      headingRef.current?.scrollIntoView?.({ block: "nearest" });
    }
    previousQuestionId.current = visibleQuestionId;
  }, [visibleQuestionId]);

  return (
    <main className="min-h-dvh bg-background px-4 py-3 sm:px-6 sm:py-5 lg:px-8">
      <div
        className={cn(
          "mx-auto space-y-4",
          documents.length > 1 ? "max-w-7xl" : "max-w-5xl",
        )}
      >
        <nav
          aria-label="Navigation du diagnostic"
          className="flex flex-wrap items-center justify-between gap-x-3"
        >
          <Button asChild variant="ghost" className="min-h-11 px-2">
            <Link to="/diagnostic">Quitter et reprendre plus tard</Link>
          </Button>
          <span className="text-sm text-muted-foreground">
            Sans chronomètre
          </span>
        </nav>
        {state.terminal ? (
          <Card className="mx-auto max-w-lg">
            <CardHeader>
              <CardTitle as="h1" className="text-h2">
                Session de diagnostic expirée
              </CardTitle>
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
          <Card className="mx-auto max-w-lg">
            <CardHeader>
              <CardTitle as="h1" className="text-h2">
                {state.completion.completed
                  ? "Diagnostic terminé"
                  : "Diagnostic incomplet"}
              </CardTitle>
              <CardDescription>
                {!state.completion.completed
                  ? "Nous n’avons pas assez de réponses pour estimer votre niveau. Vous pouvez recommencer lorsque la banque est disponible."
                  : state.completion.results_require_account
                    ? "Créez un compte pour débloquer votre niveau estimé et les premières pistes de pratique."
                    : "Votre profil de compréhension est prêt."}
              </CardDescription>
            </CardHeader>
            <CardFooter>
              <Button asChild className="min-h-11 w-full">
                <Link
                  to={
                    state.completion.completed
                      ? `/diagnostic/${attemptId}/results`
                      : "/diagnostic"
                  }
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
            <header className="space-y-2">
              <h1 ref={headingRef} tabIndex={-1} className="text-h2">
                {documents.some((doc) => doc.modality === "listening")
                  ? "Diagnostic d’écoute"
                  : "Diagnostic de lecture"}
              </h1>
              {question && (
                <>
                  <p className="text-sm text-muted-foreground">
                    {grouped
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
                </>
              )}
            </header>
            {state.error && (
              <Alert variant="destructive">
                <AlertTitle>
                  {state.answerSaved
                    ? grouped
                      ? "Réponses sauvegardées, chargement interrompu"
                      : "Réponse sauvegardée, chargement interrompu"
                    : "Connexion interrompue"}
                </AlertTitle>
                <AlertDescription>
                  Vos réponses validées restent sauvegardées. Réessayez pour
                  continuer.
                  <Button
                    variant="outline"
                    className="mt-3 flex min-h-11"
                    disabled={busy}
                    onClick={state.retry}
                  >
                    Réessayer
                  </Button>
                </AlertDescription>
              </Alert>
            )}
            {!question ? (
              state.error ? null : (
                <div role="status">
                  <span className="sr-only">
                    {state.finished
                      ? "Finalisation de votre diagnostic"
                      : "Chargement du diagnostic"}
                  </span>
                  <Skeleton className="h-80 rounded-xl" />
                </div>
              )
            ) : (
              <div
                className={cn(
                  "grid items-start gap-4 lg:gap-6",
                  documents.length > 1 &&
                    "md:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]",
                  documents.length === 1 && "md:grid-cols-2",
                  !documents.length && "mx-auto max-w-2xl",
                )}
              >
                {documents.length > 0 && attemptId && (
                  <QuestionDocuments
                    key={question.id}
                    documents={documents}
                    documentOwners={owners}
                    attemptId={attemptId}
                    questionId={question.id}
                    onReady={onDocumentReady}
                    layout="reading"
                  />
                )}
                <Card className="@container min-w-0">
                  {question.group_instruction && (
                    <CardHeader className="p-4 sm:p-5">
                      <CardDescription className="text-foreground">
                        {question.group_instruction}
                      </CardDescription>
                    </CardHeader>
                  )}
                  <CardContent className="divide-y divide-border p-0 sm:p-0">
                    {visibleQuestions.map((item, index) => {
                      const saved = state.savedAnswers[item.id];
                      return (
                        <section
                          key={item.id}
                          className={cn(
                            "space-y-3 p-4 sm:p-5",
                            index === 0 &&
                              question.group_instruction &&
                              "pt-0 sm:pt-0",
                          )}
                        >
                          <div className="space-y-1">
                            <h2 className="whitespace-pre-wrap text-base leading-relaxed font-semibold text-pretty sm:text-lg">
                              {item.prompt}
                            </h2>
                            {item.instructions && (
                              <p className="whitespace-pre-wrap text-sm text-muted-foreground">
                                {item.instructions}
                              </p>
                            )}
                          </div>
                          <AnswerGroup
                            questionId={item.id}
                            prompt={item.prompt}
                            options={item.options}
                            selectedOptionId={saved || selections[item.id]}
                            onSelect={(optionId) =>
                              setSelections((previous) => ({
                                ...previous,
                                [item.id]: optionId,
                              }))
                            }
                            disabled={disabled || Boolean(saved)}
                            compact={grouped || documents.length > 1}
                            assetEndpoint={
                              attemptId
                                ? `/guest/diagnostic/attempts/${attemptId}/questions/${item.id}/assets`
                                : undefined
                            }
                          />
                          {saved && (
                            <p className="flex items-center gap-2 text-xs text-muted-foreground">
                              <Check className="size-4" aria-hidden="true" />
                              Réponse sauvegardée.
                            </p>
                          )}
                        </section>
                      );
                    })}
                  </CardContent>
                  <CardFooter className="flex-col items-stretch gap-2 px-4 pb-4 sm:px-5 sm:pb-5">
                    <p role="status" className="text-xs text-muted-foreground">
                      {state.isSubmittingAnswer
                        ? "Enregistrement…"
                        : grouped
                          ? "Répondez à toutes les questions pour valider. Vos réponses seront définitives."
                          : "Une fois validée, votre réponse devient définitive."}
                    </p>
                    <Button
                      className="min-h-11 gap-2"
                      disabled={!canConfirm || disabled}
                      onClick={() =>
                        state.confirmAnswers(
                          pendingQuestions.map((item) => ({
                            questionId: item.id,
                            selectedOptionId: selections[item.id],
                          })),
                        )
                      }
                    >
                      {state.isSubmittingAnswer
                        ? "Enregistrement…"
                        : "Valider et continuer"}
                      <ArrowRight className="size-4" aria-hidden="true" />
                    </Button>
                  </CardFooter>
                </Card>
              </div>
            )}
          </>
        )}
      </div>
    </main>
  );
}
