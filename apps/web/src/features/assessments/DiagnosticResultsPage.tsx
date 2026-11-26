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
import { diagnosticDate, diagnosticResultsSchema } from "./diagnosticContracts";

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
          <Card className="rounded-2xl border-0 shadow-sm">
            <CardHeader>
              <CardTitle className="text-2xl font-semibold">
                Créez un compte pour débloquer vos résultats
              </CardTitle>
              <CardDescription>
                Votre diagnostic est sauvegardé. Retrouvez votre niveau estimé
                en lecture et vos premières pistes de pratique après connexion.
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
              <Card className="rounded-2xl border-0 shadow-sm">
                <CardHeader>
                  <CardDescription>
                    Compréhension écrite · Profil préliminaire
                  </CardDescription>
                  <CardTitle className="text-2xl font-semibold">
                    {report.complete
                      ? report.estimated_level_label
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
                      La lecture uniquement, dans la plage A2–B2. Compréhension
                      orale, expression écrite et expression orale : non
                      évaluées. Les compétences absentes du rapport n’ont pas
                      été évaluées.
                    </AlertDescription>
                  </Alert>
                  <p className="text-xs text-muted-foreground">
                    {data.disclaimer}
                  </p>
                </CardContent>
              </Card>
              {report.complete ? (
                <>
                  <Card className="rounded-2xl border-0 shadow-sm">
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
                      <Button asChild variant="outline" className="min-h-11"><Link to="/onboarding">Personnaliser mon objectif</Link></Button>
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
                    <Card className="rounded-2xl border-0 shadow-sm">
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
                  <Card className="rounded-2xl border-0 shadow-sm">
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
                  {report.retake_available_at && (
                    <p className="text-sm text-muted-foreground">
                      Prochain diagnostic possible à partir du{" "}
                      {diagnosticDate(report.retake_available_at)}. En
                      attendant, vos exercices enrichissent votre profil.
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
