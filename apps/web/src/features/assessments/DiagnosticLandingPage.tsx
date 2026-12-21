import { useState } from "react";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { ArrowRight, BookOpen, Headphones } from "lucide-react";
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
import { diagnosticOverviewSchema } from "./diagnosticContracts";

export function DiagnosticLandingPage() {
  const [format, setFormat] = useState("ce");
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const overview = useQuery({
    queryKey: ["diagnostic", "overview", isAuthenticated],
    queryFn: async () =>
      diagnosticOverviewSchema.parse(
        await apiClient("/guest/diagnostic", { credentials: "include" }),
      ),
    retry: false,
    staleTime: 0,
    refetchOnMount: "always",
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
          body: JSON.stringify({
            format: overview.data?.listening_available ? format : "ce",
          }),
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
  const exhausted = data?.attempts_remaining === 0 && !canResume;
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
            <Card>
              <CardHeader>
                <CardTitle as="h1" className="text-h2">
                  {data.title === "Votre premier diagnostic de lecture"
                    ? "Diagnostic de compréhension"
                    : data.title}
                </CardTitle>
                <CardDescription>
                  {canResume
                    ? "Reprenez votre diagnostic à la dernière réponse validée."
                    : exhausted
                      ? "Vous avez terminé vos deux diagnostics."
                      : data.last_result_id
                        ? "Choisissez le format de votre second et dernier diagnostic."
                        : "Choisissez les compétences à évaluer. Les questions s’adaptent à vos réponses, du niveau A1 au niveau C2."}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-5">
                {!canResume && !exhausted && (
                  <fieldset className="space-y-3">
                    <legend className="font-semibold">
                      Format du diagnostic
                    </legend>
                    <RadioGroup
                      value={data.listening_available ? format : "ce"}
                      onValueChange={setFormat}
                      aria-label="Format du diagnostic"
                      disabled={start.isPending}
                    >
                      {[
                        {
                          value: "ce",
                          title: "Lecture (CE)",
                          minutes: data.estimated_completion_time_minutes,
                          available: true,
                          icon: BookOpen,
                        },
                        {
                          value: "ce_co",
                          title: "Lecture et écoute (CE + CO)",
                          minutes: data.combined_estimated_minutes,
                          available: data.listening_available,
                          icon: Headphones,
                        },
                      ].map(
                        ({ value, title, minutes, available, icon: Icon }) => (
                          <Label
                            key={value}
                            htmlFor={value}
                            className="flex min-h-16 items-center gap-3 rounded-xl border border-border p-4 has-[[data-state=checked]]:border-primary has-[[data-state=checked]]:bg-accent"
                          >
                            <RadioGroupItem
                              value={value}
                              id={value}
                              disabled={!available}
                            />
                            <Icon
                              aria-hidden="true"
                              className="size-5 shrink-0"
                            />
                            <span className="grid gap-1">
                              <span>{title}</span>
                              <span className="text-sm font-normal text-muted-foreground">
                                {minutes && `Environ ${minutes} min · `}
                                {available
                                  ? `${data.min_items * (value === "ce" ? 1 : 2)} à ${data.max_items * (value === "ce" ? 1 : 2)} questions`
                                  : "Disponible après validation des questions audio"}
                              </span>
                            </span>
                          </Label>
                        ),
                      )}
                    </RadioGroup>
                  </fieldset>
                )}
                {canResume && (
                  <p className="font-medium">
                    {data.active_format === "ce_co"
                      ? "Lecture et écoute (CE + CO)"
                      : "Lecture (CE)"}
                  </p>
                )}
                {!exhausted && (
                  <Alert>
                    <AlertTitle>À votre rythme, sans chronomètre</AlertTitle>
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
                )}
                {start.isError && (
                  <Alert variant="destructive">
                    <AlertTitle>Démarrage impossible</AlertTitle>
                    <AlertDescription>{start.error.message}</AlertDescription>
                  </Alert>
                )}
              </CardContent>
              <CardFooter className="flex flex-col items-stretch gap-3 p-6 sm:p-8">
                {!exhausted && (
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
                        : data.last_result_id
                          ? "Démarrer mon dernier diagnostic"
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
                {exhausted && isAuthenticated && (
                  <Button asChild className="min-h-11">
                    <Link to="/practice">Continuer la pratique</Link>
                  </Button>
                )}
                <CardDescription className="text-center text-xs">
                  Estimation indicative interne, sans valeur de certification
                  officielle. Vous pouvez effectuer deux diagnostics complets.
                </CardDescription>
              </CardFooter>
            </Card>
          )
        )}
      </div>
    </main>
  );
}
