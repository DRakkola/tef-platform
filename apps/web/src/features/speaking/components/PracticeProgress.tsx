import { z } from "zod";
import { useQuery } from "@tanstack/react-query";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { request } from "@/features/learning/api";

export const skills: Record<string, string> = {
  inquiry: "Questions et relances",
  persuasion: "Argumentation",
  interaction: "Interaction",
  grammar: "Grammaire",
  vocabulary: "Lexique",
  pronunciation: "Prononciation",
  fluency: "Fluidité",
  coherence: "Cohérence",
  register: "Registre",
  task: "Réalisation de la tâche",
};
const scores = z.record(z.string(), z.number());
export const progressSchema = z.object({
  guided: z.boolean().optional(),
  repeat: z.boolean().optional(),
  current: scores,
  baseline: scores,
  previous: scores,
  same_task: scores,
  recurring: z.array(z.string()),
  priorities: z.array(
    z.object({ area: z.string(), drill: z.string(), observation: z.string() }),
  ),
});
export function FocusPicker({
  focus,
  change,
}: {
  focus: string[] | undefined;
  change: (v: string[]) => void;
}) {
  const history = useQuery({
    queryKey: ["speaking", "progress"],
    queryFn: () => request(progressSchema.nullable(), "/speaking/progress"),
    retry: false,
    staleTime: 0,
  });
  const selected = focus ?? history.data?.priorities.map((p) => p.area) ?? [];
  return (
    <fieldset className="space-y-2 rounded-2xl border px-4 pb-3 sm:col-span-2">
      <legend className="px-1 text-sm font-semibold">Priorités du coach</legend>
      <p className="text-sm text-muted-foreground">
        Choisissez jusqu’à deux objectifs. Vous pouvez demander de l’aide à tout
        moment.
      </p>
      {history.isPending ? (
        <p role="status">Chargement…</p>
      ) : history.isError ? (
        <Button variant="link" onClick={() => void history.refetch()}>
          Recharger mes suggestions
        </Button>
      ) : (
        history.data?.priorities.map((p) => (
          <p className="text-sm" key={p.area}>
            <strong>{skills[p.area]}</strong> · {p.drill}
          </p>
        ))
      )}
      <div className="grid sm:grid-cols-2">
        {Object.entries(skills).map(([key, label]) => (
          <Label key={key} className="flex min-h-11 gap-2">
            <Checkbox
              checked={selected.includes(key)}
              disabled={!selected.includes(key) && selected.length >= 2}
              onCheckedChange={(v) =>
                change(
                  v ? [...selected, key] : selected.filter((s) => s !== key),
                )
              }
            />
            {label}
          </Label>
        ))}
      </div>
    </fieldset>
  );
}
export function PracticeProgress({
  value: p,
}: {
  value: z.infer<typeof progressSchema>;
}) {
  if(p.guided) return <p>Vous avez utilisé une aide. Cette séance reste dans votre historique et ne modifie pas votre progression autonome.</p>;
  if (!Object.keys(p.current).length)
    return (
      <p>
        Les réponses autonomes sont encore insuffisantes pour établir une
        comparaison.
      </p>
    );
  return (
    <section className="space-y-3 rounded-2xl bg-surface-muted p-4">
      <h3 className="text-lg font-bold">Ma progression</h3>
      <p>
        {p.repeat ? "Sujet déjà travaillé. La progression sur des sujets inédits reste inchangée." : Object.keys(p.previous).length
          ? "Évolution sur 100, à difficulté comparable sur des sujets inédits."
          : "Cette séance servira de point de départ pour vos prochaines conversations."}
      </p>
      {Object.entries(p.current).map(([k, n]) => {
        const delta = n - p.previous[k];
        return (
          <div
            key={k}
            className="flex flex-wrap items-baseline justify-between gap-x-4 border-b pb-2 tabular-nums"
          >
            <div>
              <strong>
                {skills[k]} · {n}/100
              </strong>
              <p className="text-muted-foreground">
                {p.baseline[k] != null && "Départ " + p.baseline[k]}
                {p.previous[k] != null && " · Dernière séance " + p.previous[k]}
                {p.same_task[k] != null && " · Même sujet " + p.same_task[k]}
              </p>
            </div>
            {Number.isFinite(delta) && (
              <Badge variant="outline">
                {delta > 0 ? "+" : ""}
                {delta} pt{Math.abs(delta) > 1 ? "s" : ""}
              </Badge>
            )}
          </div>
        );
      })}
      {p.priorities.map((v) => (
        <div key={v.area}>
          <p className="font-semibold">
            {skills[v.area]}
            {p.recurring.includes(v.area) ? " · À retravailler" : ""}
          </p>
          <p>{v.drill}</p>
        </div>
      ))}
    </section>
  );
}
