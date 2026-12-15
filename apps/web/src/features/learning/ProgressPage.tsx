import { ProfileOverview, ProfileDetails } from "./UnifiedProfile";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, BookOpen, Headphones, Mic, PenLine } from "lucide-react";
import { useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MicroFeedbackWidget } from "@/features/feedback/MicroFeedbackWidget";
import {
  dateLabel,
  drillSkillsPageSchema,
  evidenceSchema,
  modalityLabels,
  request,
  useJourney,
} from "./api";
import {
  PracticeRhythm,
  ProgressComparison,
  ProgressGoal,
  ProgressLevel,
  ProgressMilestone,
  type Modality,
} from "./ProgressSummary";
import { formatScore } from "./progressFormatting";
import { Failure, Frame, Pager, Pending } from "./Shared";
import { SimulationRecommendation } from "./SimulationPages";

const modalitySchema = z.enum(["reading", "listening", "writing", "speaking"]);
const periodSchema = z.enum(["all", "7d", "30d", "90d"]);
const pageSchema = z.string().regex(/^\d+$/).transform(Number).pipe(z.int().min(1).max(100000));
const skillSchema = z.uuid();
const pageSize = 20;
const filterTriggerClass = "h-11 min-w-0 text-left text-xs sm:text-sm [&>span]:line-clamp-none [&>span]:min-w-0 [&>span]:truncate [&>svg]:shrink-0";
const modalities = [
  { value: "reading", label: "Lecture", icon: BookOpen },
  { value: "listening", label: "Écoute", icon: Headphones },
  { value: "writing", label: "Écriture", icon: PenLine },
  { value: "speaking", label: "Oral", icon: Mic },
] as const;
const periods = {
  all: "Tout l’historique",
  "7d": "7 derniers jours",
  "30d": "30 derniers jours",
  "90d": "90 derniers jours",
};
const sourceLabels: Record<string, string> = {
  assessment: "Évaluation",
  assessment_item: "Question d’évaluation",
  exercise: "Exercice",
  practice: "Entraînement",
  writing: "Production écrite",
  speaking: "Production orale",
  ai_evaluation: "Évaluation par IA",
  teacher_evaluation: "Évaluation par un professeur",
};

export function LearningProgressPage() {
  const journey = useJourney();
  const historyHeading = useRef<HTMLHeadingElement>(null);
  const [params, setParams] = useSearchParams();
  const modality = modalitySchema.catch("reading").parse(params.get("modality"));
  const period = periodSchema.catch("all").parse(params.get("range"));
  const page = pageSchema.catch(1).parse(params.get("page"));
  const comprehension = modality === "reading" || modality === "listening";
  const skill = comprehension ? skillSchema.nullable().catch(null).parse(params.get("skill_id")) : null;
  const filtered = skill !== null || period !== "all";
  const evidence = useQuery({
    queryKey: ["learning", "evidence", modality, page, period, skill],
    queryFn: ({ signal }) => {
      const query = new URLSearchParams({
        modality,
        page: String(page),
        page_size: String(pageSize),
        range: period,
      });
      if (skill) query.set("skill_id", skill);
      return request(evidenceSchema, `/students/me/evidence?${query}`, { signal });
    },
    retry: false,
  });
  const skills = useQuery({
    queryKey: ["learning", "progress-skills", modality],
    queryFn: ({ signal }) =>
      request(drillSkillsPageSchema, `/practice/catalog/skills?modality=${modality}&page_size=50`, { signal }),
    enabled: comprehension,
    retry: false,
  });

  function changeFilters({
    nextModality = modality,
    nextSkill = skill,
    nextPeriod = period,
    nextPage = 1,
  }: {
    nextModality?: Modality;
    nextSkill?: string | null;
    nextPeriod?: z.infer<typeof periodSchema>;
    nextPage?: number;
  }) {
    const next = new URLSearchParams({ modality: nextModality });
    if (nextSkill) next.set("skill_id", nextSkill);
    if (nextPeriod !== "all") next.set("range", nextPeriod);
    if (nextPage > 1) next.set("page", String(nextPage));
    setParams(next, { preventScrollReset: true });
  }

  const data = journey.data;
  const coverage = data?.coverage.find((item) => item.modality === modality);
  const band = data?.cefr_bands[modality];
  const skillOptions = skills.data?.items ?? [];
  const selectedSkill = skillOptions.find((item) => item.id === skill)?.name
    || evidence.data?.items.find((item) => item.skill_id === skill)?.skill_name
    || "Compétence sélectionnée";
  const feedbackPath = data?.feedback_pending && data.feedback_path?.startsWith(`/${modality}/`)
    ? data.feedback_path
    : null;

  return (
    <Frame title="Ma progression">
      {data?.learning_profile && <ProfileOverview profile={data.learning_profile} selected={modality} />}
      <Tabs
        value={modality}
        onValueChange={(value) => changeFilters({ nextModality: modalitySchema.parse(value), nextSkill: null })}
      >
        <TabsList aria-label="Modalité" className="grid h-auto w-full grid-cols-4 gap-1 rounded-2xl p-1 sm:w-fit">
          {modalities.map(({ value, label, icon: Icon }) => (
            <TabsTrigger
              key={value}
              value={value}
              aria-label={`${label} · ${modalityLabels[value]}`}
              className="min-h-11 min-w-0 gap-1.5 px-1 text-xs sm:px-4 sm:text-sm"
            >
              <Icon aria-hidden="true" className="hidden size-4 sm:inline" />
              {label}
            </TabsTrigger>
          ))}
        </TabsList>

        <TabsContent value={modality} className="min-w-0 space-y-4 pt-2">
          <div className="flex flex-wrap items-end gap-x-3 gap-y-2">
            {comprehension && (
              <div className="min-w-0 flex-1 space-y-1.5 sm:max-w-xs">
                <label htmlFor="progress-skill" className="text-sm font-medium">Compétence</label>
                <Select
                  value={skill ?? "all"}
                  onValueChange={(value) => changeFilters({ nextSkill: value === "all" ? null : value })}
                >
                  <SelectTrigger id="progress-skill" className={filterTriggerClass}>
                    <SelectValue>
                      {skill ? selectedSkill : (
                        <>
                          <span className="min-[360px]:hidden">Toutes</span>
                          <span className="max-[359px]:hidden">Toutes les compétences</span>
                        </>
                      )}
                    </SelectValue>
                  </SelectTrigger>
                  <SelectContent className="max-w-[calc(100vw-2rem)]">
                    <SelectItem value="all">Toutes les compétences</SelectItem>
                    {skill && !skillOptions.some((option) => option.id === skill) && (
                      <SelectItem value={skill}>{selectedSkill}</SelectItem>
                    )}
                    {skillOptions.map((option) => (
                      <SelectItem key={option.id} value={option.id}>{option.name}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}
            <div className="min-w-0 basis-36 space-y-1.5 sm:basis-48">
              <label htmlFor="progress-range" className="text-sm font-medium">Période</label>
              <Select value={period} onValueChange={(value) => changeFilters({ nextPeriod: periodSchema.parse(value) })}>
                <SelectTrigger id="progress-range" className={filterTriggerClass}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(periods).map(([value, label]) => (
                    <SelectItem key={value} value={value}>{label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          {comprehension && skills.isError && (
            <Failure retry={() => void skills.refetch()} message="La liste des compétences n’a pas pu être chargée." />
          )}

          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,19rem)]">
            <div className="min-w-0 space-y-4">
              {data?.learning_profile && <ProfileDetails profile={data.learning_profile} key={modality} modality={modality} />}
              {(!data?.learning_profile || filtered) && <ProgressComparison
                modality={modality}
                comparison={filtered ? evidence.data?.comparison : coverage}
                skill={skill}
                skillName={skill ? selectedSkill : undefined}
                pending={filtered ? evidence.isPending : journey.isPending}
                retry={filtered
                  ? evidence.isError ? () => void evidence.refetch() : undefined
                  : journey.isError ? () => void journey.refetch() : undefined}
              />}
              {data && <ProgressLevel band={band} coverage={coverage} feedbackPath={feedbackPath} />}
              {data && data.projection_status !== "current" && (
                <p role="status" className="text-sm text-muted-foreground">
                  {data.projection_status === "stale"
                    ? "Vos réponses sont enregistrées. La mise à jour des résultats prend plus de temps que prévu."
                    : "Vos réponses sont enregistrées. La mise à jour des résultats est en cours."}
                </p>
              )}
            </div>

            {data && (
              <aside aria-label="Activité et prochaines étapes" className="min-w-0 space-y-4 xl:col-start-2 xl:row-span-2 xl:row-start-1">
                <PracticeRhythm summary={data.weekly_summary} />
                <ProgressMilestone modality={modality} band={band} coverage={coverage} />
                <SimulationRecommendation simulation={data.simulation} showPractice />
                {data.goal && <ProgressGoal goal={data.goal} />}
              </aside>
            )}

            <Card className="min-w-0 rounded-3xl xl:col-start-1 xl:row-start-2">
              <CardHeader>
                <CardTitle as="h2" tabIndex={-1} ref={historyHeading}>Historique des résultats</CardTitle>
                <CardDescription>{modalityLabels[modality]} · {periods[period]}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {evidence.isPending ? (
                  <Pending />
                ) : evidence.isError ? (
                  <Failure retry={() => void evidence.refetch()} message="L’historique n’a pas pu être chargé." />
                ) : (
                  <>
                    {evidence.data.items.length > 0 ? (
                      <ul className="divide-y divide-border">
                        {evidence.data.items.map((row) => {
                          const activity = sourceLabels[row.source_type] ?? "Activité évaluée";
                          const title = row.skill_name || activity;
                          const score = formatScore(row.normalized_score, comprehension);
                          return (
                            <li key={row.id} className="flex items-start justify-between gap-2 py-3 first:pt-0 last:pb-0">
                              <div className="min-w-0">
                                <p className="wrap-break-word text-sm font-semibold">{title}</p>
                                <p className="mt-1 wrap-break-word text-xs text-muted-foreground">
                                  {row.skill_name && `${activity} · `}
                                  <time dateTime={row.observed_at}>{dateLabel(row.observed_at)}</time>
                                </p>
                              </div>
                              <div className="flex shrink-0 items-center gap-1 text-sm font-semibold tabular-nums sm:gap-2">
                                <span>{score}</span>
                                {row.activity_path && (
                                  <Button asChild variant="ghost" size="icon" className="size-11">
                                    <Link to={row.activity_path} aria-label={`Voir l’activité · ${title} · ${dateLabel(row.observed_at)}`}>
                                      <ArrowUpRight aria-hidden="true" />
                                    </Link>
                                  </Button>
                                )}
                              </div>
                            </li>
                          );
                        })}
                      </ul>
                    ) : (
                      <div className="space-y-3">
                        <p className="text-sm text-muted-foreground">
                          {page > 1
                            ? "Aucun résultat sur cette page."
                            : filtered
                              ? "Aucun résultat pour ces filtres."
                              : "Vos prochaines activités évaluées s’afficheront ici."}
                        </p>
                        {filtered && (
                          <Button variant="outline" className="min-h-11" onClick={() => changeFilters({ nextSkill: null, nextPeriod: "all" })}>
                            Effacer les filtres
                          </Button>
                        )}
                      </div>
                    )}
                    <Pager
                      page={page}
                      total={evidence.data.total}
                      size={pageSize}
                      onPage={(nextPage) => {
                        historyHeading.current?.focus();
                        changeFilters({ nextPage });
                      }}
                    />
                  </>
                )}
              </CardContent>
            </Card>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            {data && <p className="text-sm text-muted-foreground">{data.disclaimer}</p>}
            <MicroFeedbackWidget inline />
          </div>
        </TabsContent>
      </Tabs>
    </Frame>
  );
}
