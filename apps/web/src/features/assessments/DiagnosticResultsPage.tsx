import { useEffect } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { apiClient, ApiError } from "@/core/api";
import { useAuth } from "@/features/auth";
import { claimGuestDiagnostic } from "@/features/auth/AuthContext";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Collapsible,
  CollapsibleTrigger,
  CollapsibleContent,
} from "@/components/ui/collapsible";
import { ErrorState } from "@/components/common/ErrorState";
import { diagnosticResultsSchema } from "./diagnosticContracts";

export function DiagnosticResultsPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const results = useQuery({
    queryKey: ["diagnostic", id, "results", isAuthenticated],
    queryFn: async () => {
      const claim = isAuthenticated ? await claimGuestDiagnostic() : undefined;
      const resultId =
        claim?.has_results && claim.attempt_id ? claim.attempt_id : id;
      const result = diagnosticResultsSchema.parse(
        await apiClient(`/guest/diagnostic/attempts/${resultId}/results`, {
          credentials: "include",
        }),
      );
      return { ...result, resultId: result.attempt_id || resultId };
    },
    retry: false,
    enabled: Boolean(id),
  });
  const requiresAccount =
    results.error instanceof ApiError &&
    results.error.code === "RESULTS_REQUIRE_ACCOUNT";
  const data = results.data;
  useEffect(() => {
    if (data?.resultId && data.resultId !== id)
      navigate(`/diagnostic/${data.resultId}/results`, { replace: true });
  }, [data?.resultId, id, navigate]);
  const report = data?.diagnostic;
  const exercise = data?.recommended_exercises[0];
  const returnTo = encodeURIComponent(`/diagnostic/${id}/results`);

  return (
    <main className="min-h-dvh bg-background px-4 py-8 sm:py-12">
      <div className="mx-auto max-w-3xl space-y-6">
        <nav aria-label="Navigation des résultats">
          <Button asChild variant="ghost" className="min-h-11">
            <Link to={isAuthenticated ? "/dashboard" : "/diagnostic"}>
              Accueil
            </Link>
          </Button>
        </nav>
        {results.isPending ? (
          <Skeleton
            className="h-80 rounded-2xl"
            aria-label="Chargement des résultats"
          />
        ) : requiresAccount ? (
          <Card>
            <CardHeader>
              <CardTitle as="h1" className="text-h2">
                Créez un compte pour débloquer vos résultats
              </CardTitle>
              <CardDescription>
                Votre diagnostic est sauvegardé. Retrouvez votre niveau estimé
                et vos premières pistes de pratique après connexion.
              </CardDescription>
            </CardHeader>
            <CardFooter className="flex flex-col items-stretch gap-3">
              <Button asChild className="min-h-11">
                <Link to={`/register?next=${returnTo}`}>
                  Créer un compte gratuit
                </Link>
              </Button>
              <Button asChild variant="outline" className="min-h-11">
                <Link to={`/login?next=${returnTo}`}>J’ai déjà un compte</Link>
              </Button>
            </CardFooter>
          </Card>
        ) : results.isError ? (
          <ErrorState
            title="Résultats indisponibles"
            description="Vos réponses restent sauvegardées. Réessayez pour retrouver vos résultats."
            onRetry={() => void results.refetch()}
          />
        ) : (
          report &&
          data && (
            <>
              <Card>
                <CardHeader>
                  <CardDescription>
                    {report.scope === "reading_listening"
                      ? "Lecture et écoute"
                      : "Lecture"}{" "}
                    · Profil préliminaire
                  </CardDescription>
                  <CardTitle as="h1" className="text-h2">
                    {report.complete
                      ? report.scope === "reading_listening"
                        ? "Vos niveaux estimés"
                        : report.estimated_level_label
                      : "Diagnostic incomplet"}
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <p className="text-sm text-muted-foreground">
                    {report.answered_count} réponses enregistrées.{" "}
                    {report.complete
                      ? "Ce premier repère sera affiné au fil de vos exercices."
                      : `Au moins ${report.minimum_answers} réponses dans une session valide sont nécessaires. Aucun niveau n’est attribué.`}
                  </p>
                  <Alert>
                    <AlertTitle>Ce que ce diagnostic mesure</AlertTitle>
                    <AlertDescription>
                      {report.scope === "reading_listening"
                        ? "Compréhension écrite et compréhension orale. L’expression écrite et orale sera évaluée séparément."
                        : "Compréhension écrite uniquement. L’écoute et l’expression écrite et orale seront évaluées séparément."}
                    </AlertDescription>
                  </Alert>
                  {report.complete && report.scope === "reading_listening" && (
                    <dl className="grid gap-3 sm:grid-cols-2">
                      {Object.entries(report.levels_by_modality).map(
                        ([mode, level]) => (
                          <div key={mode} className="rounded-xl bg-muted p-4">
                            <dt className="text-sm">
                              {mode === "listening"
                                ? "Compréhension orale"
                                : "Compréhension écrite"}
                            </dt>
                            <dd className="font-semibold">{level} estimé</dd>
                          </div>
                        ),
                      )}
                    </dl>
                  )}
                  <p className="text-xs text-muted-foreground">
                    {data.disclaimer}
                  </p>
                </CardContent>
              </Card>
              {report.complete ? (
                <>
                  <Card>
                    <CardHeader>
                      <CardTitle>Votre prochaine étape</CardTitle>
                      <CardDescription>
                        {exercise
                          ? exercise.reason
                          : "Continuez avec un exercice de lecture pour préciser ce premier profil."}
                      </CardDescription>
                    </CardHeader>
                    <CardContent>
                      {exercise && (
                        <p className="font-medium">{exercise.title}</p>
                      )}
                    </CardContent>
                    <CardFooter className="flex flex-wrap gap-3">
                      <Button asChild variant="outline" className="min-h-11">
                        <Link to="/onboarding">Personnaliser mon objectif</Link>
                      </Button>
                      <Button asChild className="min-h-11">
                        <Link
                          to={
                            exercise
                              ? `/exercises/${exercise.id}`
                              : "/practice?category=reading"
                          }
                        >
                          {exercise
                            ? "Commencer cet exercice"
                            : "Explorer la pratique de lecture"}
                        </Link>
                      </Button>
                    </CardFooter>
                  </Card>
                  {(data.strengths.length > 0 ||
                    data.weaknesses.length > 0) && (
                    <Card>
                      <CardHeader>
                        <CardTitle>Premiers signaux observés</CardTitle>
                        <CardDescription>
                          Ces pistes reposent sur plusieurs documents
                          indépendants. Elles restent à confirmer.
                        </CardDescription>
                      </CardHeader>
                      <CardContent className="space-y-4">
                        {data.strengths.length > 0 && (
                          <section aria-label="Points d’appui">
                            <h2 className="mb-2 font-medium">Points d’appui</h2>
                            <ul className="space-y-2">
                              {data.strengths.map((text) => (
                                <li key={text} className="text-sm">
                                  {text}
                                </li>
                              ))}
                            </ul>
                          </section>
                        )}
                        {data.weaknesses.length > 0 && (
                          <section aria-label="Pistes de pratique">
                            <h2 className="mb-2 font-medium">
                              Pistes de pratique
                            </h2>
                            <ul className="space-y-2">
                              {data.weaknesses.map((text) => (
                                <li key={text} className="text-sm">
                                  {text}
                                </li>
                              ))}
                            </ul>
                          </section>
                        )}
                      </CardContent>
                    </Card>
                  )}
                  <Card>
                    <CardHeader>
                      <CardTitle>Compétences rencontrées</CardTitle>
                      <CardDescription>
                        Une réponse isolée ne suffit pas à établir une force ou
                        une difficulté.
                      </CardDescription>
                    </CardHeader>
                    <CardContent>
                      <ul className="space-y-5">
                        {report.assessed_skills.map((skill) => (
                          <li key={skill.skill_id} className="space-y-1">
                            <p className="text-sm font-medium">{skill.name}</p>
                            <p className="text-xs text-muted-foreground">
                              {skill.question_count} question(s)
                            </p>
                            <Badge variant="secondary">
                              {skill.evidence_label}
                            </Badge>
                          </li>
                        ))}
                      </ul>
                    </CardContent>
                  </Card>
                  {data.mistakes.length > 0 && (
                    <Collapsible>
                      <CollapsibleTrigger asChild>
                        <Button variant="outline" className="min-h-11">
                          Revoir mes réponses à travailler
                        </Button>
                      </CollapsibleTrigger>
                      <CollapsibleContent className="space-y-4 pt-4">
                        {data.mistakes.map((mistake) => (
                          <Card
                            key={mistake.question_id}
                            className="rounded-2xl border-0"
                          >
                            <CardHeader>
                              <CardTitle className="text-base">
                                {mistake.prompt}
                              </CardTitle>
                            </CardHeader>
                            <CardContent className="space-y-2 text-sm">
                              <p>Votre réponse : {mistake.user_answer}</p>
                              <p>Réponse attendue : {mistake.correct_answer}</p>
                              <p>{mistake.explanation}</p>
                            </CardContent>
                          </Card>
                        ))}
                      </CollapsibleContent>
                    </Collapsible>
                  )}
                  {report.attempts_remaining > 0 ? (
                    <Button asChild variant="outline" className="min-h-11">
                      <Link to="/diagnostic">
                        Choisir le format de mon dernier diagnostic
                      </Link>
                    </Button>
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      Vos deux diagnostics sont terminés.
                    </p>
                  )}
                </>
              ) : (
                <Button asChild className="min-h-11">
                  <Link to="/diagnostic">Recommencer le diagnostic</Link>
                </Button>
              )}
              <Button asChild variant="outline" className="min-h-11">
                <Link to="/dashboard">Voir mon tableau de bord</Link>
              </Button>
            </>
          )
        )}
      </div>
    </main>
  );
}
