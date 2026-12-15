import { ProfileOverview } from "./UnifiedProfile";
import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { BookOpen, CalendarDays, Target } from "lucide-react";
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
import { MicroFeedbackWidget } from "@/features/feedback/MicroFeedbackWidget";
import {
  useJourney,
  useRefreshLearning,
  mutate,
  modalityLabels,
  dateLabel,
  type Journey,
} from "./api";
import { Frame, Pending, Failure, PlanCard } from "./Shared";
import { modalityPresentation } from "./presentation";
import { QuickPracticeAction } from "./QuickPracticeAction";
import { SimulationRecommendation } from "./SimulationPages";

function LearningFocus({
  diagnostic,
  goal,
}: {
  diagnostic: Journey["reading_diagnostic"];
  goal: Journey["goal"];
}) {
  const confirmed = goal?.confirmed_gaps.slice(0, 3) ?? [];
  const preliminary = diagnostic?.practice_priorities ?? [];
  if (!diagnostic && confirmed.length === 0) return null;

  return (
    <Card className="min-w-0">
      <CardHeader>
        <CardTitle as="h2" className="flex items-center gap-2">
          {diagnostic && (
            <BookOpen className="size-5 shrink-0" aria-hidden="true" />
          )}
          {diagnostic ? "Mon bilan de lecture" : "Compétences à travailler"}
        </CardTitle>
        {diagnostic && (
          <CardDescription>Estimation préliminaire</CardDescription>
        )}
      </CardHeader>
      <CardContent className="space-y-3">
        {diagnostic && (
          <p className="font-semibold text-foreground">
            {diagnostic.estimated_level_label}
          </p>
        )}
        {confirmed.length > 0 ? (
          <>
            {diagnostic && (
              <h3 className="text-sm font-semibold">
                Compétences à travailler
              </h3>
            )}
            <ul className="list-disc space-y-1 ps-5 text-sm text-muted-foreground">
              {confirmed.map((skill) => (
                <li key={`${skill.modality}:${skill.skill_id}`}>
                  {skill.skill_name}{" "}
                  <span>· {modalityLabels[skill.modality]}</span>
                </li>
              ))}
            </ul>
          </>
        ) : preliminary.length > 0 ? (
          <>
            <h3 className="text-sm font-semibold">
              Pistes de pratique à confirmer
            </h3>
            <ul className="list-disc space-y-1 ps-5 text-sm text-muted-foreground">
              {preliminary.map((skill) => (
                <li key={skill.skill_id}>{skill.skill_name}</li>
              ))}
            </ul>
          </>
        ) : (
          <p className="text-sm text-muted-foreground">
            Les observations actuelles ne dégagent pas de priorité. Une courte
            séance de lecture affinera votre profil.
          </p>
        )}
      </CardContent>
      <CardFooter>
        {diagnostic && (
          <Button asChild variant="outline" className="min-h-11">
            <Link to={`/diagnostic/${diagnostic.attempt_id}/results`}>
              Voir mon bilan
            </Link>
          </Button>
        )}
        {confirmed.length > 0 && (
          <Button asChild variant="ghost" className="min-h-11">
            <Link to="/progress">Voir ma progression</Link>
          </Button>
        )}
        {confirmed.length === 0 && preliminary.length === 0 && (
          <Button asChild variant="ghost" className="min-h-11">
            <Link to="/practice/start?modality=reading">
              Pratiquer la lecture
            </Link>
          </Button>
        )}
      </CardFooter>
    </Card>
  );
}

const coveragePercent = new Intl.NumberFormat("fr-FR", {
  style: "percent",
  maximumFractionDigits: 1,
});

export function TodayPage() {
  const query = useJourney({ refreshOnMount: true });
  const refresh = useRefreshLearning();
  const adapt = useMutation({
    mutationFn: () => mutate("/students/me/daily-plan/adapt"),
    onSuccess: refresh,
  });
  const data = query.data;
  const next = data?.next_action;
  const hasFocus = Boolean(
    data?.reading_diagnostic || data?.goal?.confirmed_gaps.length,
  );
  return (
    <Frame
      title="Aujourd’hui"
      description="Votre prochaine étape, puis le temps de pratiquer à votre rythme."
    >
      <div><QuickPracticeAction /></div>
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
              <Button
                asChild
                variant="outline"
                className="col-start-2 mt-3 min-h-11 justify-self-start"
              >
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
          {(next || hasFocus) && (
            <div
              className={
                next && hasFocus
                  ? "grid items-start gap-4 xl:grid-cols-2"
                  : undefined
              }
            >
              {next && (
                <Card className="student-next-action min-w-0">
                  <CardHeader>
                    <CardDescription>Votre prochaine étape</CardDescription>
                    <CardTitle as="h2">{next.title}</CardTitle>
                    <CardDescription>{next.reason}</CardDescription>
                  </CardHeader>
                  <CardFooter>
                    <Button asChild className="min-h-11">
                      <Link to={next.path}>
                        {next.kind === "diagnostic"
                          ? "Commencer le diagnostic"
                          : "Continuer"}
                        {next.estimated_minutes > 0
                          ? ` · ${next.estimated_minutes} min`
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
              <LearningFocus
                diagnostic={data.reading_diagnostic}
                goal={data.goal}
              />
            </div>
          )}
          {data.learning_profile ? <ProfileOverview profile={data.learning_profile} /> : <section
            aria-label="Votre profil"
            className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
          >
            {data.coverage.map((item) => {
              const Icon = modalityPresentation[item.modality].icon;
              const band = data.cefr_bands[item.modality];
              const state =
                item.modality === "reading" &&
                item.state === "not_assessed" &&
                data.reading_diagnostic
                  ? "preliminary"
                  : item.state;
              return (
                <Card
                  key={item.modality}
                  className={`student-tint student-coverage-card student-tint-${item.modality}`}
                >
                  <CardHeader>
                    <Icon className="mb-3 size-5" aria-hidden="true" />
                    <CardTitle as="h2" className="text-base">
                      {modalityLabels[item.modality]}
                    </CardTitle>
                    <CardDescription>
                      {state === "not_assessed"
                        ? "Pas encore évalué"
                        : state === "preliminary"
                          ? "Profil préliminaire"
                          : "Performance estimée"}
                    </CardDescription>
                  </CardHeader>
                  {(band || item.estimate !== null ||
                    item.independent_observations > 0) && (
                    <CardContent className="space-y-2">
                      {band && <div>
                        <p className="font-semibold">{band.band} · Niveau CECR estimé</p>
                        <Link to={band.path} className="text-sm text-muted-foreground underline">{band.source} · {dateLabel(band.recorded_at)}</Link>
                      </div>}
                      {item.estimate !== null && (
                        <p className="text-2xl font-semibold tabular-nums">
                          {coveragePercent.format(item.estimate / 100)}
                        </p>
                      )}
                      {item.independent_observations > 0 && (
                        <p className="text-sm text-muted-foreground">
                          {item.independent_observations === 1
                            ? "1 observation indépendante"
                            : `${item.independent_observations} observations indépendantes`}
                        </p>
                      )}
                    </CardContent>
                  )}
                </Card>
              );
            })}
          </section>}
          <SimulationRecommendation simulation={data.simulation} />
          {data.feedback_pending && data.feedback_path && (
            <Alert>
              <AlertTitle>Un retour est en préparation</AlertTitle>
              <AlertDescription>
                Votre activité est sauvegardée ; votre entraînement peut
                continuer.
              </AlertDescription>
              <Button
                asChild
                variant="outline"
                className="col-start-2 mt-3 min-h-11 justify-self-start"
              >
                <Link to={data.feedback_path}>Voir l’état du retour</Link>
              </Button>
            </Alert>
          )}
          <div className="student-journey-grid">
            <PlanCard plan={data.plan} />
            <Card className="student-weekly">
              <CardHeader>
                <CalendarDays className="mb-2 size-5" aria-hidden="true" />
                <CardTitle as="h2">Cette semaine</CardTitle>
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
              {adapt.isPending
                ? "Adaptation en cours…"
                : "Adapter les activités à faire"}
            </Button>
            <Button asChild variant="outline" className="min-h-11">
              <Link to="/practice">Explorer la pratique</Link>
            </Button>
            <Button asChild variant="ghost" className="min-h-11">
              <Link to="/onboarding">Mes objectifs</Link>
            </Button>
            <MicroFeedbackWidget inline />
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
