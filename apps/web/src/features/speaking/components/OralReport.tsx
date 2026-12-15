import { Link } from "react-router-dom";
import { PracticeProgress, progressSchema } from "./PracticeProgress";
import { useState } from "react";
import { z } from "zod";
import { useMutation } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  CardDescription,
} from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { request } from "@/features/learning/api";
import type { SpeakingSessionDetail } from "../types";

const section = z.object({
  title: z.string(),
  summary: z.string(),
  level: z.string().nullable(),
  scenario_points: z.number(),
  turns: z.array(
    z.object({
      number: z.number(),
      id: z.string(),
      text: z.string(),
      offset: z.number(),
      uncertain: z.boolean(),
      assisted: z.boolean().optional(),
      verification: z.string().optional(),
    }),
  ),
  ratings: z.record(
    z.string(),
    z.object({
      score: z.number(),
      observation: z.string(),
      evidence: z.number(),
    }),
  ),
  adjustments: z.array(
    z.object({
      points: z.number(),
      explanation: z.string(),
      evidence: z.number(),
    }),
  ),
  corrections: z.array(
    z.object({
      quote: z.string(),
      why: z.string(),
      correction: z.string(),
      evidence: z.number(),
    }),
  ),
  strengths: z.array(z.string()),
  weaknesses: z.array(z.string()),
  drills: z.array(z.string()),
});
export const reportSchema = z.object({
  version: z.literal(2),
  progress: progressSchema.optional(),
  sections: z.array(section),
});
const areas: Record<string, string> = {
  task: "Réalisation de la tâche",
  interaction: "Interaction",
  register: "Registre",
  inquiry: "Questions et relances",
  persuasion: "Argumentation",
  grammar: "Grammaire",
  fluency: "Fluidité",
  pronunciation: "Prononciation",
  vocabulary: "Lexique",
  coherence: "Cohérence",
};
function Clip({ session, id }: { session: string; id: string }) {
  const clip = useMutation({
    mutationFn: () =>
      request(
        z.object({ url: z.string() }),
        "/speaking/sessions/" + session + "/clips/" + id,
      ),
  });
  return clip.data ? (
    <audio
      aria-label="Extrait de votre réponse"
      className="w-full"
      controls
      src={clip.data.url}
      onError={() => clip.reset()}
    />
  ) : (
    <Button
      size="sm"
      variant="outline"
      className="min-h-11"
      disabled={clip.isPending}
      onClick={() => clip.mutate()}
    >
      {clip.isError ? "Réessayer" : "Charger l’extrait"}
    </Button>
  );
}
export function OralReport({
  data,
  session,
}: {
  data: z.infer<typeof reportSchema>;
  session: SpeakingSessionDetail;
}) {
  const [confirm, setConfirm] = useState(false);
  const erase = useMutation({
    mutationFn: () =>
      request(
        z.object({ replay: z.boolean() }),
        "/speaking/sessions/" + session.id + "/recordings",
        { method: "DELETE" },
      ),
  });
  const audio = session.can_replay && !erase.isSuccess;
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <p>Estimation pédagogique sur les réponses vérifiées de cette séance.</p>
        <Button asChild variant="outline" className="min-h-11"><Link to="/progress?modality=speaking">Voir mon évolution à l’oral</Link></Button>
      </div>
      {data.sections.map((s, i) => {
        const link = (n: number) => (
          <a
            className="text-primary-text underline"
            href={"#turn-" + i + "-" + n}
          >
            Réponse {n}
          </a>
        );
        return (
          <Card key={i}>
            <CardHeader>
              <CardTitle as="h2">{s.title}</CardTitle>
              <CardDescription>
                {s.level
                  ? "Niveau estimé " + s.level
                  : "Éléments insuffisants pour estimer le niveau"}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-6 text-sm">
              <p>{s.summary}</p>
              <div className="space-y-4">
                {Object.entries(areas).map(([key, label]) => {
                  const r = s.ratings[key];
                  if (!r && ["inquiry", "persuasion"].includes(key))
                    return null;
                  return (
                    <div key={key} className="space-y-1">
                      <div className="flex justify-between gap-4 font-semibold">
                        <span>{label}</span>
                        <span>{r ? r.score + "/100" : "Non évalué"}</span>
                      </div>
                      {r && (
                        <>
                          <Progress value={r.score} aria-label={label} />
                          <p>
                            {r.observation} {link(r.evidence)}
                          </p>
                        </>
                      )}
                    </div>
                  );
                })}
              </div>
              {(
                [
                  ["Points forts", s.strengths],
                  ["À améliorer", s.weaknesses],
                  ["Exercices à voix haute", s.drills],
                ] as const
              ).map(
                ([title, items]) =>
                  items.length > 0 && (
                    <div key={title}>
                      <h3 className="font-bold">{title}</h3>
                      <ul className="list-disc space-y-1 pl-5">
                        {items.map((v, k) => (
                          <li key={k}>{v}</li>
                        ))}
                      </ul>
                    </div>
                  ),
              )}
              {data.progress ? (
                <PracticeProgress value={data.progress} />
              ) : (
                <div>
                  <h3 className="font-bold">
                    Points du scénario · {s.scenario_points}
                  </h3>
                  <p className="text-muted-foreground">
                    Ces points d’entraînement ne modifient pas votre niveau
                    estimé.
                  </p>
                  {s.adjustments.map((a, k) => (
                    <p key={k}>
                      {a.points > 0 ? "+" : ""}
                      {a.points} · {a.explanation} {link(a.evidence)}
                    </p>
                  ))}
                </div>
              )}
              <h3 className="font-bold">Vos réponses et corrections</h3>
              {s.turns.map((t) => (
                <article
                  key={t.id}
                  id={"turn-" + i + "-" + t.number}
                  className="scroll-mt-24 space-y-3 rounded-2xl bg-surface-muted p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <strong>
                      Réponse {t.number} · {Math.floor(t.offset / 60)} min{" "}
                      {t.offset % 60} s
                    </strong>
                    {audio && <Clip id={t.id} session={session.id} />}
                  </div>
                  <blockquote>« {t.text} »</blockquote>
                  {t.assisted ? (
                    <Badge variant="outline">Avec aide · hors évaluation</Badge>
                  ) : (
                    t.uncertain && (
                      <>
                        <Badge variant="outline">
                          Transcription incertaine · non évaluée
                        </Badge>
                        {t.verification && (
                          <p>Autre lecture possible · {t.verification}</p>
                        )}
                      </>
                    )
                  )}
                  {s.corrections
                    .filter((c) => c.evidence === t.number)
                    .map((c, j) => (
                      <div key={j} className="border-l-2 border-primary pl-3">
                        <p>
                          {c.quote} → <strong>{c.correction}</strong>
                        </p>
                        <p>{c.why}</p>
                      </div>
                    ))}
                </article>
              ))}
            </CardContent>
          </Card>
        );
      })}
      {audio && (
        <div className="flex flex-wrap gap-2">
          <Button
            disabled={erase.isPending}
            variant="outline"
            onClick={() => (confirm ? erase.mutate() : setConfirm(true))}
          >
            {confirm
              ? "Confirmer la suppression"
              : "Supprimer mes enregistrements"}
          </Button>
          {confirm && (
            <Button variant="ghost" onClick={() => setConfirm(false)}>
              Annuler
            </Button>
          )}
          {erase.isError && (
            <p role="alert">Impossible de supprimer les extraits. Réessayez.</p>
          )}
        </div>
      )}
      {erase.isSuccess && (
        <p role="status">Accès désactivé. Suppression des extraits en cours.</p>
      )}
    </>
  );
}
