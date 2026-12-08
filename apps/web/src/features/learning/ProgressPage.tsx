import { Link, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { Activity, CalendarDays, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import {
  useJourney,
  request,
  drillSkillsPageSchema,
  evidenceSchema,
  modalityLabels,
  dateLabel,
} from "./api";
import { Frame, Pending, Failure, Pager } from "./Shared";
import { SimulationRecommendation } from "./SimulationPages";
const modalitySchema = z.enum(["reading", "listening", "writing", "speaking"]);
export function LearningProgressPage() {
  const journey = useJourney();
  const [params, setParams] = useSearchParams();
  const modality = modalitySchema.catch("reading").parse(params.get("modality"));
  const skill = z.uuid().nullable().catch(null).parse(params.get("skill_id"));
  const [page, setPage] = useState(1);
  const [period, setPeriod] = useState("all");
  const evidence = useQuery({
    queryKey: ["learning", "evidence", modality, page, period, skill],
    queryFn: () =>
      request(
        evidenceSchema,
        `/students/me/evidence?modality=${modality}&page=${page}&page_size=20&range=${period}${skill ? `&skill_id=${skill}` : ""}`,
      ),
    retry: false,
  });
  const comprehension = modality === "reading" || modality === "listening";
  const skills = useQuery({
    queryKey: ["learning", "progress-skills", modality],
    queryFn: ({ signal }) => request(drillSkillsPageSchema, `/practice/catalog/skills?modality=${modality}&page_size=50`, { signal }),
    enabled: comprehension,
    retry: false,
  });
  return (
    <Frame
      title="Ma progression"
      description="Séparez votre régularité, vos résultats et les compétences réellement observées."
    >
      {journey.isPending ? (
        <Pending />
      ) : journey.isError || !journey.data ? (
        <Failure retry={() => void journey.refetch()} />
      ) : (
        <>
          <section
            aria-label="Votre activité cette semaine"
            className="student-stat-grid"
          >
            {[
              {
                icon: Activity,
                title: "Activités terminées",
                value: journey.data.weekly_summary.completed_activities,
                tint: "reading",
              },
              {
                icon: CalendarDays,
                title: "Jours de pratique",
                value: journey.data.weekly_summary.practice_days,
                tint: "writing",
              },
              {
                icon: RotateCcw,
                title: "Révisions consultées",
                value: journey.data.weekly_summary.reviewed_items,
                tint: "review",
              },
            ].map(({ icon: Icon, title, value, tint }) => (
              <Card
                key={title}
                className={`student-tint student-tint-${tint} border-0`}
              >
                <CardHeader>
                  <Icon className="mb-2 size-5" aria-hidden="true" />
                  <CardDescription>{title}</CardDescription>
                </CardHeader>
                <CardContent>
                  <p className="student-stat-number">{value}</p>
                  <p className="mt-1 text-sm">cette semaine</p>
                </CardContent>
              </Card>
            ))}
          </section>
          <p className="text-sm text-muted-foreground">
            La régularité est utile ; elle ne constitue pas à elle seule une
            mesure de niveau.
          </p>
          {journey.data.goal && (
            <Card>
              <CardHeader>
                <CardTitle>Objectif {journey.data.goal.target_level}</CardTitle>
                <CardDescription>
                  {journey.data.goal.assessed_modalities}/4 modalités disposent
                  d’observations suffisamment fiables. Les autres restent à
                  évaluer.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {journey.data.goal.confirmed_gaps.length ? (
                  journey.data.goal.confirmed_gaps.map((gap) => (
                    <p
                      key={`${gap.modality}:${gap.skill_id}`}
                      className="text-sm"
                    >
                      {modalityLabels[gap.modality]} · {gap.skill_name} : écart
                      estimé de {gap.gap} points au repère de préparation
                      interne.
                    </p>
                  ))
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Les prochaines activités permettront de préciser les écarts
                    à votre objectif. L’absence d’écart confirmé ne signifie pas
                    que votre préparation est complète.
                  </p>
                )}
              </CardContent>
            </Card>
          )}
          <div className="flex flex-wrap items-center gap-3">
            {comprehension && (
              <Select value={skill ?? "all"} onValueChange={(value) => {
                setParams(value === "all" ? { modality } : { modality, skill_id: value });
                setPage(1);
              }}>
                <SelectTrigger className="min-h-11 w-56" aria-label="Compétence observée">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">Toutes les compétences</SelectItem>
                  {skill && !skills.data?.items.some((entry) => entry.id === skill) && (
                    <SelectItem value={skill}>{evidence.data?.items[0]?.skill_name || "Compétence sélectionnée"}</SelectItem>
                  )}
                  {skills.data?.items.map((entry) => <SelectItem key={entry.id} value={entry.id}>{entry.name}</SelectItem>)}
                </SelectContent>
              </Select>
            )}
            <Select
              value={period}
              onValueChange={(value) => {
                setPeriod(value);
                setPage(1);
              }}
            >
              <SelectTrigger
                className="min-h-11 w-56"
                aria-label="Période des observations"
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {[
                  ["all", "Tout l’historique"],
                  ["7d", "7 derniers jours"],
                  ["30d", "30 derniers jours"],
                  ["90d", "90 derniers jours"],
                ].map(([value, label]) => (
                  <SelectItem key={value} value={value}>
                    {label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <Tabs
            value={modality}
            onValueChange={(value) => {
              setParams({ modality: modalitySchema.parse(value) });
              setPage(1);
            }}
          >
            <TabsList className="flex h-auto flex-wrap justify-start">
              {journey.data.coverage.map((item) => (
                <TabsTrigger
                  className="min-h-11"
                  key={item.modality}
                  value={item.modality}
                >
                  {modalityLabels[item.modality]}
                </TabsTrigger>
              ))}
            </TabsList>
            {journey.data.coverage.map((item) => {
              const comparison = skill || period !== "all" ? evidence.data?.comparison : item;
              const band = journey.data.cefr_bands[item.modality];
              return (
              <TabsContent
                key={item.modality}
                value={item.modality}
                className="space-y-5"
              >
                <Card>
                  <CardHeader>
                    <CardTitle>{modalityLabels[item.modality]}</CardTitle>
                    <CardDescription>
                      {item.state === "not_assessed"
                        ? "Pas encore évalué"
                        : item.state === "preliminary"
                          ? "Données préliminaires, à consolider sur des documents différents"
                          : "Performance estimée sur les compétences observées"}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2">
                    {band && <div>
                      <p className="text-xl font-semibold">{band.band} · Niveau CECR estimé</p>
                      <Link to={band.path} className="text-sm text-muted-foreground underline">{band.source} · {dateLabel(band.recorded_at)}</Link>
                    </div>}
                    {item.estimate !== null && (
                      <p className="text-2xl font-semibold">{item.estimate}%</p>
                    )}
                    <p>
                      {item.independent_observations} observations indépendantes
                    </p>
                    <p className="font-medium">
                      {comparison?.trend === "improving"
                        ? "Progression observée"
                        : comparison?.trend === "declining"
                          ? "Des acquis à consolider"
                          : comparison?.trend === "stable"
                            ? "Résultats comparables stables"
                            : "Davantage de questions inédites sont nécessaires pour mesurer une évolution"}
                    </p>
                    {comparison?.recent_accuracy != null && (
                      <p className="text-sm">
                        Questions inédites comparables :{" "}
                        {comparison.previous_accuracy}% auparavant →{" "}
                        {comparison.recent_accuracy}% récemment
                      </p>
                    )}
                    {(item.modality === "reading" || item.modality === "listening") && (
                      <Button asChild variant="outline" className="min-h-11">
                        <Link to={`/practice?modality=${item.modality}${skill ? `&skill_id=${skill}` : ""}`}>{skill ? "Pratiquer cette compétence" : "Trouver un exercice"}</Link>
                      </Button>
                    )}
                    <p className="text-sm text-muted-foreground">
                      Fiabilité des observations :{" "}
                      {Math.round(item.confidence * 100)}%. Aucun niveau n’est
                      attribué aux autres modalités à partir de ce résultat.
                    </p>
                  </CardContent>
                </Card>
                {evidence.isPending ? (
                  <Pending />
                ) : evidence.isError || !evidence.data ? (
                  <Failure retry={() => void evidence.refetch()} />
                ) : (
                  <>
                    {evidence.data.items.map((row) => (
                      <Card key={row.id}>
                        <CardHeader>
                          <CardTitle className="text-base">
                            {row.skill_name || "Compétence observée"}
                          </CardTitle>
                          <CardDescription>
                            {dateLabel(row.observed_at)} · {row.source_type}
                          </CardDescription>
                        </CardHeader>
                        <CardContent className="flex flex-wrap gap-3">
                          <Badge variant="outline">
                            Résultat : {row.normalized_score}%
                          </Badge>
                          {row.activity_path && (
                            <Button
                              asChild
                              variant="outline"
                              className="min-h-11"
                            >
                              <Link to={row.activity_path}>
                                Voir l’activité
                              </Link>
                            </Button>
                          )}
                        </CardContent>
                      </Card>
                    ))}
                    {evidence.data.items.length === 0 && (
                      <p className="text-sm text-muted-foreground">
                        Vos prochaines activités fourniront les premières
                        observations.
                      </p>
                    )}
                    <Pager
                      page={page}
                      total={evidence.data.total}
                      onPage={setPage}
                    />
                  </>
                )}
              </TabsContent>
            )})}
          </Tabs>
          <SimulationRecommendation simulation={journey.data.simulation} showPractice />
          <p className="student-surface-note">
            {journey.data.disclaimer}{" "}
            {journey.data.projection_status !== "current"
              ? "Mise à jour en cours ou retardée : vos réponses sont enregistrées."
              : ""}
          </p>
        </>
      )}
    </Frame>
  );
}
