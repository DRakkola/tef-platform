import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Target, CalendarDays } from "lucide-react";
import { Button } from "@/components/ui/button";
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
  useJourney,
  useRefreshLearning,
  mutate,
  modalityLabels,
  dateLabel,
} from "./api";
import { Frame, Pending, Failure, PlanCard } from "./Shared";
import { modalityPresentation } from "./presentation";
export function TodayPage() {
  const query = useJourney();
  const refresh = useRefreshLearning();
  const adapt = useMutation({
    mutationFn: () => mutate("/students/me/daily-plan/adapt"),
    onSuccess: refresh,
  });
  const data = query.data;
  return (
    <Frame
      title="Aujourd’hui"
      description="Votre prochaine étape, puis le temps de pratiquer à votre rythme."
    >
      {query.isPending ? (
        <Pending />
      ) : query.isError || !data ? (
        <Failure retry={() => void query.refetch()} />
      ) : (
        <>
          {data.exam_date_passed && (
            <Alert>
              <AlertTitle>Votre échéance est passée</AlertTitle>
              <AlertDescription>
                Actualisez votre objectif ou choisissez un entraînement de
                maintien.
              </AlertDescription>
              <Button asChild variant="outline" className="mt-3 min-h-11">
                <Link to="/onboarding">Ajuster mon objectif</Link>
              </Button>
            </Alert>
          )}
          {data.inactivity_days >= 7 && (
            <Alert>
              <AlertTitle>Reprendre en douceur</AlertTitle>
              <AlertDescription>
                Une courte session suffit pour retrouver votre routine. Les
                anciennes observations restent dans votre historique.
              </AlertDescription>
            </Alert>
          )}
          {data.next_action && (
            <Card className="student-next-action">
              <CardHeader>
                <CardDescription>Votre prochaine étape</CardDescription>
                <CardTitle>{data.next_action.title}</CardTitle>
                <CardDescription>{data.next_action.reason}</CardDescription>
              </CardHeader>
              <CardFooter>
                <Button asChild className="min-h-11">
                  <Link to={data.next_action.path}>
                    Continuer
                    {data.next_action.estimated_minutes > 0
                      ? ` · ${data.next_action.estimated_minutes} min`
                      : ""}
                  </Link>
                </Button>
                <Button
                  asChild
                  variant="outline"
                  className="student-hero-secondary min-h-11"
                >
                  <Link to="/onboarding">
                    <Target className="size-4" aria-hidden="true" />
                    Mes objectifs
                  </Link>
                </Button>
              </CardFooter>
            </Card>
          )}
          <section
            aria-label="Votre profil"
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
          >
            {data.coverage.map((item) => {
              const Icon = modalityPresentation[item.modality].icon;
              return (
                <Card
                  key={item.modality}
                  className={`student-tint student-coverage-card student-tint-${item.modality}`}
                >
                  <CardHeader>
                    <Icon className="mb-3 size-5" aria-hidden="true" />
                    <CardTitle className="text-base">
                      {modalityLabels[item.modality]}
                    </CardTitle>
                    <CardDescription>
                      {item.state === "not_assessed"
                        ? "Pas encore évalué"
                        : item.state === "preliminary"
                          ? "Profil préliminaire"
                          : "Performance estimée"}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2">
                    {item.estimate !== null && (
                      <p className="text-2xl font-semibold tabular-nums">
                        {item.estimate}%
                      </p>
                    )}
                    <p className="text-sm text-muted-foreground">
                      {item.independent_observations} observations indépendantes
                    </p>
                  </CardContent>
                </Card>
              );
            })}
          </section>
          {data.feedback_pending && data.feedback_path && (
            <Alert>
              <AlertTitle>Un retour est en préparation</AlertTitle>
              <AlertDescription>
                Votre activité est sauvegardée ; votre entraînement peut
                continuer.
              </AlertDescription>
              <Button asChild variant="outline" className="mt-3 min-h-11">
                <Link to={data.feedback_path}>Voir l’état du retour</Link>
              </Button>
            </Alert>
          )}
          <div className="student-journey-grid">
            <PlanCard plan={data.plan} />
            <Card className="student-weekly">
              <CardHeader>
                <CalendarDays className="mb-2 size-5" aria-hidden="true" />
                <CardTitle>Cette semaine</CardTitle>
                <CardDescription>
                  Chaque séance compte dans votre routine.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <dl>
                  <div>
                    <dt>activités terminées</dt>
                    <dd>{data.weekly_summary.completed_activities}</dd>
                  </div>
                  <div>
                    <dt>jours de pratique</dt>
                    <dd>{data.weekly_summary.practice_days}</dd>
                  </div>
                  <div>
                    <dt>révisions consultées</dt>
                    <dd>{data.weekly_summary.reviewed_items}</dd>
                  </div>
                </dl>
              </CardContent>
              <CardFooter>
                <Button asChild variant="outline" className="min-h-11">
                  <Link to="/progress">Comprendre ma progression</Link>
                </Button>
              </CardFooter>
            </Card>
          </div>
          <div className="student-quick-links">
            <Button
              variant="outline"
              className="min-h-11"
              disabled={adapt.isPending}
              onClick={() => adapt.mutate()}
            >
              Adapter les activités à faire
            </Button>
            <Button asChild variant="outline" className="min-h-11">
              <Link to="/practice">Explorer la pratique</Link>
            </Button>
            <Button asChild variant="ghost" className="min-h-11">
              <Link to="/onboarding">Mes objectifs</Link>
            </Button>
          </div>
          {adapt.isError && (
            <Failure
              retry={() => adapt.mutate()}
              message="Le plan n’a pas pu être adapté. Les activités conservées restent disponibles."
            />
          )}
          <p className="student-surface-note">
            {data.disclaimer}{" "}
            {data.projection_status === "stale"
              ? "Actualisation retardée : les réponses restent enregistrées."
              : data.projection_status === "pending"
                ? "Mise à jour du profil en cours."
                : data.last_calculated_at
                  ? `Dernier calcul : ${dateLabel(data.last_calculated_at)}.`
                  : "Votre profil s’enrichira après vos activités."}
          </p>
        </>
      )}
    </Frame>
  );
}
