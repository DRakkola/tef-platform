import { ArrowRight, CalendarDays, Check, ChevronDown, Circle, Flag } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { dateLabel, modalityLabels, type Journey } from "./api";
import { formatScore, progressNumber } from "./progressFormatting";
import { Failure } from "./Shared";

export type Modality = Journey["coverage"][number]["modality"];
type Coverage = Journey["coverage"][number];
type Comparison = Pick<Coverage, "trend" | "previous_accuracy" | "recent_accuracy">;
type Band = Journey["cefr_bands"][string];

const signed = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1, signDisplay: "exceptZero" });
const weekday = new Intl.DateTimeFormat("fr-FR", { weekday: "short", timeZone: "UTC" });
const calendarDate = new Intl.DateTimeFormat("fr-FR", { dateStyle: "full", timeZone: "UTC" });

const verdicts: Record<string, string> = {
  improving: "Progression observée",
  stable: "Résultats stables",
  declining: "Des acquis à consolider",
};

function hasComparison(comparison: Comparison | null | undefined): comparison is Comparison & {
  previous_accuracy: number;
  recent_accuracy: number;
} {
  return comparison?.previous_accuracy != null && comparison.recent_accuracy != null
    && Object.hasOwn(verdicts, comparison.trend);
}

export function ProgressComparison({
  modality,
  comparison,
  skillName,
  skill,
  pending,
  retry,
}: {
  modality: Modality;
  comparison: Comparison | null | undefined;
  skillName: string | undefined;
  skill: string | null;
  pending: boolean;
  retry?: () => void;
}) {
  const comparable = hasComparison(comparison);
  const comprehension = modality === "reading" || modality === "listening";
  const practicePath = {
    reading: "/practice?modality=reading",
    listening: "/practice?modality=listening",
    writing: "/writing",
    speaking: "/speaking?mode=evaluation",
  }[modality];
  const practiceLabel = {
    reading: "Pratiquer la lecture",
    listening: "Pratiquer l’écoute",
    writing: "Pratiquer l’écriture",
    speaking: "Pratiquer l’oral",
  }[modality];

  return (
    <Card className="rounded-3xl">
      <CardHeader className="gap-2 pb-4 sm:pb-4">
        <p className="text-sm font-semibold text-primary-text">{modalityLabels[modality]}</p>
        <CardTitle as="h2" className="text-h2">
          {comparable ? verdicts[comparison.trend] : "Votre évolution"}
        </CardTitle>
        {skillName && <CardDescription className="wrap-break-word">{skillName}</CardDescription>}
      </CardHeader>
      <CardContent>
        {retry ? (
          <Failure retry={retry} message="La comparaison n’a pas pu être chargée." />
        ) : pending ? (
          <div role="status" aria-label="Chargement de la comparaison" className="space-y-4">
            <Skeleton className="h-9 w-24" />
            <Skeleton className="h-2 w-full" />
            <Skeleton className="h-2 w-full" />
          </div>
        ) : comparable ? (
          <>
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <p className="text-sm font-medium text-muted-foreground">
                {comprehension ? "Précision observée" : "Score observé sur 100"}
              </p>
              <div className={cn("text-2xl font-bold tabular-nums", comparison.trend === "improving" && "text-primary-text")}>
                {signed.format(comparison.recent_accuracy - comparison.previous_accuracy)}
                <span aria-hidden="true" className="ml-1 text-sm font-semibold">pts</span>
                <span className="sr-only">{comprehension ? " points de pourcentage" : " points"}</span>
              </div>
            </div>
            <dl className="mt-3 space-y-3">
              {[
                { label: "Avant", score: comparison.previous_accuracy },
                { label: "Récemment", score: comparison.recent_accuracy },
              ].map(({ label, score }, index) => (
                <div key={label} className="space-y-1.5">
                  <div className="flex items-baseline justify-between gap-2 text-sm">
                    <dt>{label}</dt>
                    <dd className="font-semibold tabular-nums">{formatScore(score, comprehension)}</dd>
                  </div>
                  <Progress
                    aria-hidden="true"
                    value={score}
                    className="h-2.5"
                    indicatorClassName={cn("motion-reduce:transition-none", index === 0 && "bg-muted-foreground")}
                  />
                </div>
              ))}
            </dl>
            <p className="mt-4 text-sm text-muted-foreground">
              {comprehension
                ? "Moyennes calculées sur des documents inédits et comparables pour la période choisie."
                : "Moyennes calculées sur des productions évaluées selon des critères comparables."}
            </p>
          </>
        ) : (
          <div className="rounded-xl bg-muted/50 p-4">
            <p className="text-sm font-semibold">La comparaison reste à établir</p>
            <p className="mt-1 text-sm text-muted-foreground">
              {comprehension
                ? "Pratiquez sur plusieurs documents différents de même niveau pour comparer vos premiers résultats aux plus récents."
                : "Obtenez des évaluations sur plusieurs productions comparables pour suivre votre évolution."}
            </p>
          </div>
        )}
      </CardContent>
      <CardFooter>
        <Button asChild className="min-h-11 w-full sm:w-auto">
          <Link to={`${practicePath}${skill ? `&skill_id=${skill}` : ""}`}>
            {skill ? "Pratiquer cette compétence" : practiceLabel}
            <ArrowRight aria-hidden="true" />
          </Link>
        </Button>
      </CardFooter>
    </Card>
  );
}

export function ProgressLevel({
  band,
  coverage,
  feedbackPath,
}: {
  band?: Band;
  coverage: Coverage | undefined;
  feedbackPath: string | null;
}) {
  const status = feedbackPath
    ? "Votre évaluation est en cours."
    : coverage?.state === "not_assessed" || !coverage
      ? "À évaluer"
      : "Estimation CECR à établir";
  return (
    <Card className="rounded-3xl">
      <CardHeader className="flex-row items-center justify-between gap-3">
        <div className="min-w-0 flex-1 space-y-1.5">
          <CardTitle as="h2">Niveau CECR estimé</CardTitle>
          <CardDescription>
            {band ? <>{band.source} · <time dateTime={band.recorded_at}>{dateLabel(band.recorded_at)}</time></> : status}
          </CardDescription>
        </div>
        {band && (
          <span className="rounded-xl bg-accent px-3 py-2 text-h2 text-primary-text tabular-nums">{band.band}</span>
        )}
      </CardHeader>
      <CardContent className="space-y-2">
        {band && (
          <Button asChild variant="outline" className="min-h-11">
            <Link to={band.path}>Voir le résultat <ArrowRight aria-hidden="true" /></Link>
          </Button>
        )}
        {feedbackPath && (
          <Button asChild variant="outline" className="min-h-11">
            <Link to={feedbackPath}>Suivre mon évaluation <ArrowRight aria-hidden="true" /></Link>
          </Button>
        )}
        {coverage && (
          <Collapsible>
            {(band || feedbackPath) && <Separator className="my-2" />}
            <CollapsibleTrigger asChild>
              <Button variant="ghost" className="group min-h-11 w-full justify-between px-0 text-left">
                Comprendre mes résultats
                <ChevronDown aria-hidden="true" className="group-data-[state=open]:rotate-180" />
              </Button>
            </CollapsibleTrigger>
            <CollapsibleContent className="space-y-1 text-sm text-muted-foreground">
              <p>{coverage.independent_observations} observations indépendantes dans cette modalité</p>
              {coverage.independent_observations > 0 && (
                <p>Fiabilité des observations · {formatScore(Math.round(coverage.confidence * 100), true)}</p>
              )}
              {coverage.state === "preliminary" && <p>Les premières observations restent à consolider.</p>}
            </CollapsibleContent>
          </Collapsible>
        )}
      </CardContent>
    </Card>
  );
}

export function PracticeRhythm({ summary }: { summary: Journey["weekly_summary"] }) {
  const days = summary.days;
  const activeDays = days?.filter((day) => day.practiced).length ?? summary.practice_days;
  const activeLabel = `${activeDays} jour${activeDays > 1 ? "s" : ""} de pratique`;
  return (
    <Card className="rounded-3xl">
      <CardHeader className="gap-2 pb-4 sm:pb-4">
        <CardTitle as="h2" className="flex items-center gap-2">
          <CalendarDays aria-hidden="true" className="size-4 shrink-0 text-primary-text" />
          {days ? "7 derniers jours" : "Activité récente"}
        </CardTitle>
        <CardDescription>{activeLabel}</CardDescription>
      </CardHeader>
      {days && (
        <CardContent className="px-4 sm:px-5">
          <ol className="grid grid-cols-7 gap-1">
            {days.map((day, index) => {
              const date = new Date(`${day.date}T00:00:00Z`);
              const today = index === days.length - 1;
              const Icon = day.practiced ? Check : Circle;
              return (
                <li key={day.date} className="flex flex-col items-center gap-1.5 text-xs">
                  <span className="sr-only">
                    {calendarDate.format(date)} · {day.practiced ? "Pratiqué" : "Aucune activité"}{today ? " · aujourd’hui" : ""}
                  </span>
                  <span aria-hidden="true" className={cn("text-muted-foreground", today && "font-semibold text-foreground")}>
                    {weekday.format(date).replace(".", "")}
                  </span>
                  <span
                    aria-hidden="true"
                    className={cn(
                      "grid size-7 place-items-center rounded-full border sm:size-8",
                      day.practiced ? "border-transparent bg-accent text-primary-text" : "border-border bg-muted/40 text-muted-foreground",
                      today && "border-primary",
                    )}
                  >
                    <Icon className={day.practiced ? "size-4" : "size-2"} />
                  </span>
                </li>
              );
            })}
          </ol>
        </CardContent>
      )}
    </Card>
  );
}

export function ProgressMilestone({
  modality,
  band,
  coverage,
}: {
  modality: Modality;
  band?: Band;
  coverage?: Coverage;
}) {
  const simulation = band?.path.startsWith("/attempts/") || band?.path.startsWith("/simulations/");
  const compared = hasComparison(coverage);
  const reached = simulation || compared;
  const next =
    modality === "reading" || modality === "listening"
      ? "Pratiquer sur de nouveaux documents"
      : "Faire évaluer une production";

  return (
    <Card variant="muted" className="rounded-3xl">
      <CardHeader className="flex-row items-start gap-3 p-4 sm:p-4">
        <span className="grid size-9 shrink-0 place-items-center rounded-full bg-accent text-primary-text">
          {reached ? <Check aria-hidden="true" className="size-4" /> : <Flag aria-hidden="true" className="size-4" />}
        </span>
        <div className="min-w-0 space-y-1.5">
          <CardTitle as="h2" className="text-sm">{reached ? "Repère atteint" : "Prochain repère"}</CardTitle>
          <CardDescription>
            {simulation ? "Niveau estimé en simulation" : compared ? "Premiers résultats comparables" : next}
          </CardDescription>
        </div>
      </CardHeader>
    </Card>
  );
}

export function ProgressGoal({ goal }: { goal: NonNullable<Journey["goal"]> }) {
  return (
    <Card className="rounded-3xl">
      <Collapsible>
        <CardHeader className="p-2 sm:p-2">
          <CardTitle as="h2">
            <CollapsibleTrigger asChild>
              <Button variant="ghost" className="group min-h-11 w-full justify-between px-3 text-base font-bold">
                Objectif {goal.target_level}
                <ChevronDown aria-hidden="true" className="group-data-[state=open]:rotate-180" />
              </Button>
            </CollapsibleTrigger>
          </CardTitle>
        </CardHeader>
        <CollapsibleContent>
          <CardContent className="space-y-3">
            <p className="text-sm text-muted-foreground">
              {goal.assessed_modalities} sur 4 modalités évaluées
            </p>
            {goal.confirmed_gaps.length > 0 ? (
              <ul className="space-y-2 text-sm">
                {goal.confirmed_gaps.map((gap) => (
                  <li key={`${gap.modality}:${gap.skill_id}`}>
                    <Badge variant="outline">{modalityLabels[gap.modality]}</Badge>
                    <p className="mt-1 wrap-break-word">{gap.skill_name}</p>
                    <p className="text-muted-foreground">{progressNumber.format(gap.gap)} pts d’écart au repère de préparation</p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">Les prochaines activités aideront à préciser vos priorités.</p>
            )}
          </CardContent>
        </CollapsibleContent>
      </Collapsible>
    </Card>
  );
}
