import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { ArrowRight, BookOpen, Clock, ListChecks } from "lucide-react";
import { apiClient } from "@/core/api";
import { useAuth } from "@/features/auth";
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
import { Skeleton } from "@/components/ui/skeleton";
import { ErrorState } from "@/components/common/ErrorState";
import {
  diagnosticDate,
  diagnosticOverviewSchema,
} from "./diagnosticContracts";

export function DiagnosticLandingPage() {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const overview = useQuery({
    queryKey: ["diagnostic", "overview", isAuthenticated],
    queryFn: async () =>
      diagnosticOverviewSchema.parse(
        await apiClient("/guest/diagnostic", { credentials: "include" }),
      ),
    retry: false,
  });
  const start = useMutation({
    mutationFn: async () => {
      if (!isAuthenticated)
        await apiClient("/guest/session", {
          method: "POST",
          credentials: "include",
        });
      return z.object({ id: z.string() }).parse(
        await apiClient("/guest/diagnostic/attempts", {
          method: "POST",
          credentials: "include",
        }),
      );
    },
    onSuccess: (attempt) => navigate(`/diagnostic/${attempt.id}`),
    onError: () => {
      void overview.refetch();
    },
  });
  const data = overview.data;
  const canResume = Boolean(data?.active_attempt_id);
  const coolingDown = Boolean(data?.retake_available_at && !canResume);
  return (
    <main className="min-h-dvh bg-background px-4 py-8 sm:py-16">
      <div className="mx-auto max-w-3xl space-y-6">
        <nav
          aria-label="Navigation du diagnostic"
          className="flex justify-between"
        >
          <Button asChild variant="ghost" className="min-h-11">
            <Link to={isAuthenticated ? "/dashboard" : "/"}>Accueil</Link>
          </Button>
          {!isAuthenticated && (
            <Button asChild variant="ghost" className="min-h-11">
              <Link to="/login?next=/diagnostic">Se connecter</Link>
            </Button>
          )}
        </nav>
        {overview.isPending ? (
          <Skeleton
            className="h-96 rounded-2xl"
            aria-label="Chargement du diagnostic"
          />
        ) : overview.isError ? (
          <ErrorState
            title="Diagnostic indisponible"
            description="Le diagnostic ne peut pas être chargé pour le moment."
            onRetry={() => void overview.refetch()}
          />
        ) : (
          data && (
            <Card className="rounded-2xl border-0 shadow-sm">
              <CardHeader className="space-y-3 p-6 sm:p-8">
                <CardDescription>
                  Compréhension écrite · Premier repère
                </CardDescription>
                <CardTitle className="text-2xl font-semibold sm:text-3xl">
                  {data.title}
                </CardTitle>
                <CardDescription className="text-base leading-relaxed">
                  Découvrez votre niveau estimé en lecture et les premières
                  pistes pour progresser.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-6 px-6 sm:px-8">
                <dl className="grid gap-5 sm:grid-cols-3">
                  <div>
                    <dt className="flex items-center gap-2 text-sm font-medium">
                      <ListChecks className="size-4" />
                      {data.min_items} à {data.max_items} questions
                    </dt>
                    <dd className="mt-1 text-sm text-muted-foreground">
                      La difficulté s’adapte à vos réponses.
                    </dd>
                  </div>
                  <div>
                    <dt className="flex items-center gap-2 text-sm font-medium">
                      <Clock className="size-4" />
                      Sans chronomètre
                    </dt>
                    <dd className="mt-1 text-sm text-muted-foreground">
                      Environ {data.estimated_completion_time_minutes} minutes,
                      à votre rythme.
                    </dd>
                  </div>
                  <div>
                    <dt className="flex items-center gap-2 text-sm font-medium">
                      <BookOpen className="size-4" />
                      Lecture uniquement
                    </dt>
                    <dd className="mt-1 text-sm text-muted-foreground">
                      Un repère préliminaire dans la plage A2–B2.
                    </dd>
                  </div>
                </dl>
                <Alert>
                  <AlertTitle>Avant de commencer</AlertTitle>
                  <AlertDescription className="space-y-2">
                    <p>
                      Vous pouvez reprendre votre session pendant{" "}
                      {data.resume_window_hours} heures, depuis ce navigateur.
                      Vos réponses validées sont sauvegardées et deviennent
                      définitives.
                    </p>
                    <p>
                      {isAuthenticated
                        ? "Votre résultat sera enregistré dans votre compte."
                        : "Aucun compte requis pour commencer. À la fin, créez un compte gratuit ou connectez-vous pour consulter vos résultats."}
                    </p>
                  </AlertDescription>
                </Alert>
                {coolingDown && (
                  <Alert>
                    <AlertTitle>
                      Votre dernier diagnostic est disponible
                    </AlertTitle>
                    <AlertDescription>
                      Continuez la pratique. Vous pourrez refaire le diagnostic
                      le {diagnosticDate(data.retake_available_at!)}.
                    </AlertDescription>
                  </Alert>
                )}
                {start.isError && (
                  <Alert variant="destructive">
                    <AlertTitle>Démarrage impossible</AlertTitle>
                    <AlertDescription>{start.error.message}</AlertDescription>
                  </Alert>
                )}
              </CardContent>
              <CardFooter className="flex flex-col items-stretch gap-3 p-6 sm:p-8">
                {!coolingDown && (
                  <Button
                    className="min-h-11 gap-2"
                    disabled={start.isPending}
                    onClick={() =>
                      canResume
                        ? navigate(`/diagnostic/${data.active_attempt_id}`)
                        : start.mutate()
                    }
                  >
                    {start.isPending
                      ? "Démarrage…"
                      : canResume
                        ? "Reprendre mon diagnostic"
                        : "Démarrer le diagnostic"}
                    <ArrowRight className="size-4" />
                  </Button>
                )}
                {data.last_result_id && (
                  <Button asChild variant="outline" className="min-h-11">
                    <Link to={`/diagnostic/${data.last_result_id}/results`}>
                      Voir mon dernier résultat
                    </Link>
                  </Button>
                )}
                {coolingDown && isAuthenticated && (
                  <Button asChild className="min-h-11">
                    <Link to="/practice">Continuer la pratique</Link>
                  </Button>
                )}
                <CardDescription className="text-center text-xs">
                  Estimation indicative interne, sans valeur de certification
                  officielle. Un nouveau diagnostic est possible après{" "}
                  {data.retake_interval_days} jours.
                </CardDescription>
              </CardFooter>
            </Card>
          )
        )}
      </div>
    </main>
  );
}
