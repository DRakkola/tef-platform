import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { ArrowUpRight, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardHeader,
  CardContent,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import {
  Accordion,
  AccordionItem,
  AccordionTrigger,
  AccordionContent,
} from "@/components/ui/accordion";
import { Skeleton } from "@/components/ui/skeleton";
import {
  request,
  prioritySchema,
  modalityLabels,
  dateLabel,
  type Journey,
} from "./api";
import { modalityPresentation } from "./presentation";
import { Failure } from "./Shared";

type Profile = NonNullable<Journey["learning_profile"]>;
type Mode = Profile["modalities"][number]["modality"];
const confidence: Record<string, string> = {
  insufficient: "À évaluer",
  limited: "À confirmer",
  stale: "À réévaluer",
  consistent: "Résultats concordants",
};
const states: Record<string, string> = {
  detected: "À travailler",
  recurring: "Récurrent",
  reopened: "À reprendre",
  practicing: "En pratique",
  improving: "En progrès",
  provisional: "À confirmer",
  retained: "Acquis",
};
const difficulty = z.object({
  id: z.uuid(),
  state: z.string(),
  name: z.string(),
  quote: z.string(),
  correction: z.string(),
  errors: z.number(),
  successes: z.number(),
  assisted: z.number(),
  next_review_at: z.string(),
});
const history = z.object({
  id: z.uuid(),
  observed_at: z.string(),
  data: z.object({ band: z.string(), source: z.string(), path: z.string() }),
});

function Priorities({ profile }: { profile: Profile }) {
  const cache = useQueryClient();
  const done = useMutation({
    mutationFn: (id: string) =>
      request(prioritySchema, "/learning/profile/drills/" + id + "/complete", {
        method: "POST",
      }),
    onSuccess: async () => {
      await Promise.all([
        cache.invalidateQueries({ queryKey: ["learning"] }),
        cache.invalidateQueries({ queryKey: ["speaking", "progress"] }),
      ]);
    },
  });
  if (!profile.priorities.length) return null;
  return (
    <section className="space-y-3" aria-label="Mes priorités">
      <h3 className="font-semibold">Mes priorités</h3>
      {profile.priorities.map((p) => (
        <div
          key={p.id}
          className="flex flex-wrap items-center justify-between gap-3 border-t pt-3 text-sm"
        >
          <div className="min-w-0 flex-1 basis-60 space-y-1">
            <span className="text-muted-foreground">
              {modalityLabels[p.modality]} · {p.reason}
            </span>
            <p className="font-semibold">{p.name}</p>
            <p>{p.drill}</p>
          </div>
          <Button
            variant="outline"
            size="sm"
            className="min-h-11"
            aria-label={"Exercice fait · " + p.name}
            disabled={done.isPending}
            onClick={() => done.mutate(p.id)}
          >
            <CheckCircle2 aria-hidden="true" />
            Exercice fait
          </Button>
        </div>
      ))}
      {done.isError && (
        <p role="alert">
          Enregistrement impossible. Actualisez vos priorités et réessayez.
        </p>
      )}
      <p className="text-sm text-muted-foreground" role="status">
        {done.isSuccess ? "Exercice enregistré. " : ""}Un nouvel essai autonome
        permettra de vérifier vos acquis.
      </p>
    </section>
  );
}

export function ProfileOverview({
  profile,
  selected,
}: {
  profile: Profile;
  selected?: Mode;
}) {
  return (
    <Card className="min-w-0 rounded-3xl">
      <CardHeader>
        <CardTitle as="h2">Mon niveau actuel</CardTitle>
        <CardDescription>
          Objectif {profile.target}
          {profile.nclc_target ? " · " + profile.nclc_target : ""} ·{" "}
          {profile.assessed} compétence{profile.assessed === 1 ? "" : "s"} sur 4
          évaluée{profile.assessed === 1 ? "" : "s"}. Estimations pédagogiques
          du CECR. Objectif confirmé dans {profile.ready} compétence
          {profile.ready === 1 ? "" : "s"} sur 4.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
          {profile.modalities.map((m) => {
            const Icon = modalityPresentation[m.modality].icon;
            return (
              <Link
                key={m.modality}
                to={"/progress?modality=" + m.modality}
                aria-current={selected === m.modality ? "page" : undefined}
                className="min-w-0 space-y-2 rounded-2xl border border-transparent bg-surface-muted p-4 text-sm hover:border-ring focus-visible:outline-2 focus-visible:outline-ring aria-[current=page]:border-primary aria-[current=page]:bg-accent"
              >
                <span className="flex items-center gap-2 font-semibold">
                  <Icon
                    className="size-4 shrink-0 text-primary-text"
                    aria-hidden="true"
                  />
                  {modalityLabels[m.modality]}
                </span>
                <span className="flex flex-wrap items-center gap-2">
                  <strong className="text-h2 tabular-nums">
                    {m.current?.band ?? "—"}
                  </strong>
                  <span>{confidence[m.confidence]}</span>
                </span>
                <span className="block text-xs leading-relaxed text-muted-foreground">
                  {m.current
                    ? m.current.source +
                      " · " +
                      dateLabel(m.current.recorded_at)
                    : "Une épreuve complète est nécessaire."}
                </span>
                {m.current && (
                  <span className="block text-xs">
                    {m.readiness === "reassess"
                      ? "Épreuve à refaire"
                      : m.gap
                        ? m.gap +
                          (m.gap === 1 ? " niveau" : " niveaux") +
                          " avant " +
                          m.target
                        : m.readiness === "consistent"
                          ? "Objectif confirmé"
                          : "Objectif à confirmer"}
                  </span>
                )}
              </Link>
            );
          })}
        </div>
        {profile.modalities.some((m) => m.confidence === "stale") && (
          <p className="text-sm">
            Un résultat date de plus de 90 jours. Refaites l’épreuve pour
            actualiser cette estimation.
          </p>
        )}
        <Priorities profile={profile} />
      </CardContent>
    </Card>
  );
}

function Records({ mode, retained }: { mode: Mode; retained: boolean }) {
  const [offset, change] = useState(0);
  const list = useQuery({
    queryKey: ["learning", "difficulties", mode, retained, offset],
    queryFn: () =>
      request(
        z.array(difficulty),
        "/learning/profile/difficulties?modality=" +
          mode +
          "&retained=" +
          retained +
          "&limit=6&offset=" +
          offset,
      ),
  });
  if (list.isPending)
    return <Skeleton className="h-20" aria-label="Chargement" />;
  if (list.isError) return <Failure retry={() => void list.refetch()} />;
  return (
    <div className="divide-y">
      {!list.data.length && (
        <p>
          {retained
            ? "Les réponses réussies après un délai de 14 jours apparaîtront ici."
            : "Aucune difficulté à revoir pour le moment."}
        </p>
      )}
      {list.data.slice(0, 5).map((d) => (
        <article key={d.id} className="space-y-2 py-3 [overflow-wrap:anywhere]">
          <div className="flex flex-wrap items-center gap-2">
            <strong>{d.name}</strong>
            <Badge variant="outline">{states[d.state]}</Badge>
          </div>
          {d.quote && <p>« {d.quote} »</p>}
          {d.correction && (
            <p className="font-medium">Correction proposée · {d.correction}</p>
          )}
          <p className="text-muted-foreground">
            Erreurs {d.errors} · Réussites autonomes {d.successes} · Avec aide{" "}
            {d.assisted}
          </p>
          <p>Prochaine révision · {dateLabel(d.next_review_at)}</p>
        </article>
      ))}
      {(offset > 0 || list.data.length > 5) && (
        <div className="flex flex-wrap gap-2 pt-2">
          <Button
            variant="outline"
            disabled={!offset}
            onClick={() => change(offset - 5)}
          >
            Précédent
          </Button>
          <Button
            variant="outline"
            disabled={list.data.length <= 5}
            onClick={() => change(offset + 5)}
          >
            Suivant
          </Button>
        </div>
      )}
    </div>
  );
}
function ExamHistory({ mode }: { mode: Mode }) {
  const [offset, change] = useState(0);
  const list = useQuery({
    queryKey: ["learning", "history", mode, offset],
    queryFn: () =>
      request(
        z.array(history),
        "/learning/profile/history?kind=band&modality=" +
          mode +
          "&limit=6&offset=" +
          offset,
      ),
  });
  if (list.isPending)
    return <Skeleton className="h-16" aria-label="Chargement" />;
  if (list.isError) return <Failure retry={() => void list.refetch()} />;
  return (
    <div className="space-y-2">
      <p>
        Chaque sujet inédit compte une fois. Les reprises restent consultables.
      </p>
      {list.data.slice(0, 5).map((h) => (
        <Link
          key={h.id}
          to={h.data.path}
          className="flex min-h-11 items-center justify-between gap-2 underline"
        >
          {dateLabel(h.observed_at)} · {h.data.source} · {h.data.band}
          <ArrowUpRight className="size-4 shrink-0" aria-hidden="true" />
        </Link>
      ))}
      {offset > 0 && (
        <Button variant="outline" onClick={() => change(offset - 5)}>
          Précédent
        </Button>
      )}
      {list.data.length > 5 && (
        <Button variant="outline" onClick={() => change(offset + 5)}>
          Suivant
        </Button>
      )}
    </div>
  );
}
const officialFields = z.object({
  date: z.iso.date(),
  nclc: z.number().int().min(1).max(12),
});
const declared = z.object({
  id: z.uuid(),
  observed_at: z.string(),
  data: z.object({ nclc: z.number() }),
});
function OfficialResults({ mode }: { mode: Mode }) {
  const form = useForm<z.infer<typeof officialFields>>({
    resolver: zodResolver(officialFields),
  });
  const key = ["learning", "official", mode];
  const cache = useQueryClient();
  const latest = useQuery({
    queryKey: key,
    queryFn: () =>
      request(
        z.array(declared),
        "/learning/profile/history?kind=official&modality=" + mode + "&limit=1",
      ),
  });
  const record = useMutation({
    mutationFn: (values: z.infer<typeof officialFields>) =>
      request(declared, "/learning/profile/official", {
        method: "POST",
        body: JSON.stringify({ ...values, modality: mode }),
      }),
    onSuccess: async () => {
      form.reset();
      await cache.invalidateQueries({ queryKey: key });
    },
  });
  const last = latest.data?.[0];
  return (
    <div className="space-y-3">
      <p>
        Indiquez le niveau NCLC de votre attestation pour cette compétence. La
        déclaration reste séparée des estimations pédagogiques. Une nouvelle
        saisie pour la même date remplace la précédente.
      </p>
      {latest.isError && <Failure retry={() => void latest.refetch()} />}
      {last && (
        <p className="font-semibold">
          Dernier résultat déclaré · NCLC {last.data.nclc} ·{" "}
          {new Date(last.observed_at).toLocaleDateString("fr-CA", {
            timeZone: "UTC",
          })}
        </p>
      )}
      <form
        className="grid gap-3 sm:grid-cols-2"
        onSubmit={form.handleSubmit((values) => record.mutate(values))}
      >
        <div className="space-y-2">
          <Label htmlFor="result-date">Date de l’épreuve</Label>
          <Input
            type="date"
            id="result-date"
            required
            className="rounded-xl border bg-background"
            {...form.register("date")}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="result-nclc">NCLC de 1 à 12</Label>
          <Input
            type="number"
            min={1}
            max={12}
            required
            id="result-nclc"
            className="rounded-xl border bg-background"
            {...form.register("nclc", { valueAsNumber: true })}
          />
        </div>
        <Button
          disabled={record.isPending}
          className="min-h-11 w-fit"
          type="submit"
        >
          Enregistrer le résultat
        </Button>
      </form>
      {record.isSuccess && <p role="status">Résultat enregistré.</p>}
      {(record.isError || Object.keys(form.formState.errors).length > 0) && (
        <p role="alert">
          Vérifiez la date et le niveau de votre attestation, puis réessayez.
        </p>
      )}
    </div>
  );
}
export function ProfileDetails({
  profile,
  modality,
}: {
  profile: Profile;
  modality: Mode;
}) {
  const m = profile.modalities.find((v) => v.modality === modality);
  if (!m) return null;
  return (
    <Card className="min-w-0 rounded-3xl">
      <CardHeader>
        <CardTitle as="h2">Mon évolution</CardTitle>
        <CardDescription>
          {m.volume
            ? "Départ " +
              m.baseline?.band +
              " · " +
              (m.previous
                ? "Épreuve précédente " + m.previous.band + " · "
                : "") +
              "Dernière estimation " +
              m.current?.band
            : "Vos essais autonomes serviront de point de départ."}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {m.skills.length > 0 && (
          <div className="space-y-3 text-sm">
            <p>
              Maîtrise en pratique sur 100. Les comparaisons utilisent des
              sujets différents à difficulté comparable.
            </p>
            {m.skills.map((s) => (
              <div
                key={s.code}
                className="flex items-center justify-between gap-3 border-t pt-3"
              >
                <div>
                  <strong>{s.label}</strong>
                  <p className="text-muted-foreground">
                    {s.previous !== null
                      ? "Essais comparables · " + s.previous + " → " + s.current
                      : "En attente d’un essai comparable"}
                    {s.guided > 0 ? " · Avec aide " + s.guided : ""}
                  </p>
                </div>
                <strong className="tabular-nums">
                  {s.mastery.toLocaleString("fr-CA")}
                </strong>
              </div>
            ))}
          </div>
        )}
        <Accordion type="multiple" className="mt-2">
          <AccordionItem value="reviews">
            <AccordionTrigger>
              Mes difficultés et prochaines révisions
            </AccordionTrigger>
            <AccordionContent>
              <Records mode={modality} retained={false} />
            </AccordionContent>
          </AccordionItem>
          <AccordionItem value="retained">
            <AccordionTrigger>Mes acquis</AccordionTrigger>
            <AccordionContent>
              <Records mode={modality} retained />
            </AccordionContent>
          </AccordionItem>
          {m.current && (
            <AccordionItem value="history">
              <AccordionTrigger>Historique des épreuves</AccordionTrigger>
              <AccordionContent>
                <ExamHistory mode={modality} />
              </AccordionContent>
            </AccordionItem>
          )}
          <AccordionItem value="official">
            <AccordionTrigger>Mon résultat NCLC déclaré</AccordionTrigger>
            <AccordionContent>
              <OfficialResults mode={modality} />
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </CardContent>
    </Card>
  );
}
