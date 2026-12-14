import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm, Controller } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectTrigger,
  SelectValue,
  SelectItem,
} from "@/components/ui/select";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { request } from "@/features/learning/api";

const categories: Record<string, string> = {
  override: "Contournement des instructions",
  disclosure: "Informations confidentielles",
  outsourcing: "Tâche externe",
  tangent: "Hors-sujet persistant",
  harassment: "Comportement abusif",
  privacy: "Protection des données",
  legacy: "Historique",
};
const verdicts = {
  confirmed: "Confirmé",
  false_positive: "Faux positif",
  inconclusive: "Non concluant",
};
const decision = z.object({
  verdict: z.enum(["confirmed", "false_positive", "inconclusive"]),
  note: z.string().trim().min(1, "Ajoutez une note.").max(400),
});
const eventSchema = z.object({
  id: z.uuid(),
  session_id: z.uuid(),
  title: z.string(),
  category: z.string(),
  created_at: z.string(),
  strike: z.number(),
  excerpt: z.string().nullable(),
  reviews: z.array(decision.extend({ at: z.string(), reviewer: z.string() })),
});
type EventRow = z.infer<typeof eventSchema>;
const endpoint = "/speaking/incidents";
const date = (v: string) =>
  new Date(v).toLocaleString("fr-CA", {
    dateStyle: "medium",
    timeStyle: "short",
  });
function Review({ item }: { item: EventRow }) {
  const query = useQueryClient();
  const [open, setOpen] = useState(false);
  const {
    control,
    handleSubmit,
    register,
    reset,
    formState: { errors },
  } = useForm<z.infer<typeof decision>>({
    resolver: zodResolver(decision),
    defaultValues: { verdict: "inconclusive", note: "" },
  });
  const save = useMutation({
    mutationFn: (values: z.infer<typeof decision>) =>
      request(eventSchema, endpoint + "/" + item.id + "/review", {
        method: "POST",
        body: JSON.stringify({ ...values, version: item.reviews.length }),
      }),
    onSuccess: async () => {
      await query.invalidateQueries({ queryKey: ["oral-incidents"] });
      reset();
      setOpen(false);
    },
  });
  const last = item.reviews.at(-1);
  return (
    <article className="space-y-3 py-4 text-sm [overflow-wrap:anywhere]">
      <div className="flex flex-wrap items-center gap-2">
        <strong>{categories[item.category]}</strong>
        <Badge variant="outline">
          {
            [
              "Sans sanction",
              "Redirection",
              "Avertissement",
              "Séance terminée",
            ][item.strike]
          }
        </Badge>
        <span className="text-muted-foreground">{date(item.created_at)}</span>
      </div>
      {item.excerpt && (
        <blockquote className="border-l-2 border-primary pl-3">
          {item.excerpt}
        </blockquote>
      )}
      {item.reviews.map((v, i) => (
        <p key={i}>
          <strong>{verdicts[v.verdict]}</strong> · {date(v.at)} · {v.note}
        </p>
      ))}
      {open ? (
        <form
          className="grid gap-3"
          onSubmit={handleSubmit((v) => save.mutate(v))}
        >
          <Label htmlFor={"verdict-" + item.id}>Décision</Label>
          <Controller
            control={control}
            name="verdict"
            render={({ field }) => (
              <Select value={field.value} onValueChange={field.onChange}>
                <SelectTrigger id={"verdict-" + item.id} className="min-h-11">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(verdicts).map(([k, v]) => (
                    <SelectItem key={k} value={k}>
                      {v}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
          />
          <Label htmlFor={"note-" + item.id}>
            Note de revue sans données personnelles
          </Label>
          <Textarea
            id={"note-" + item.id}
            {...register("note")}
            maxLength={400}
            required
          />
          {(errors.note || save.isError) && (
            <p role="alert">{errors.note?.message || save.error?.message}</p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button size="xl" disabled={save.isPending}>
              {save.isPending ? "Enregistrement…" : "Enregistrer l’avis"}
            </Button>
            <Button
              type="button"
              size="xl"
              variant="outline"
              onClick={() => setOpen(false)}
            >
              Annuler
            </Button>
          </div>
        </form>
      ) : (
        <Button
          variant="outline"
          className="min-h-11"
          onClick={() => setOpen(true)}
        >
          {last ? "Réexaminer" : "Examiner"}
        </Button>
      )}
      {save.isSuccess && !open && (
        <span role="status" className="ml-3">
          Avis enregistré
        </span>
      )}
    </article>
  );
}
export function IncidentReview() {
  const [filter, setFilter] = useState("all");
  const [page, setPage] = useState(0);
  const events = useQuery({
    queryKey: ["oral-incidents", filter, page],
    queryFn: () =>
      request(
        z.array(eventSchema),
        endpoint +
          "?limit=20&offset=" +
          20 * page +
          (filter === "all" ? "" : "&category=" + filter),
      ),
  });
  const groups = new Map<string, EventRow[]>();
  for (const item of events.data ?? []) {
    if (!groups.has(item.session_id)) groups.set(item.session_id, []);
    groups.get(item.session_id)?.push(item);
  }
  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <Label htmlFor="category">Catégorie</Label>
        <Select
          value={filter}
          onValueChange={(v) => {
            setPage(0);
            setFilter(v);
          }}
        >
          <SelectTrigger id="category" className="min-h-11 w-full sm:max-w-sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Toutes les catégories</SelectItem>
            {Object.entries(categories).map(([k, v]) => (
              <SelectItem key={k} value={k}>
                {v}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <p className="text-sm text-muted-foreground">
          Extraits masqués conservés 30 jours, décisions 90 jours. Aucun
          enregistrement audio. Les avis ne modifient ni le compte ni les
          crédits.
        </p>
      </div>
      {events.isPending ? (
        <p role="status">Chargement…</p>
      ) : events.isError ? (
        <Button onClick={() => void events.refetch()}>Réessayer</Button>
      ) : !groups.size ? (
        <p>
          {filter === "all" && !page
            ? "Aucun incident signalé."
            : "Aucun dossier sur cette page."}
        </p>
      ) : (
        Array.from(groups, ([id, rows]) => (
          <Card key={id}>
            <CardHeader>
              <CardTitle as="h2">{rows[0].title}</CardTitle>
              <CardDescription className="break-all">
                Séance {id}
              </CardDescription>
            </CardHeader>
            <CardContent className="divide-y">
              {rows.map((item) => (
                <Review key={item.id} item={item} />
              ))}
            </CardContent>
          </Card>
        ))
      )}
      <div className="flex gap-3">
        {page > 0 && (
          <Button
            className="min-h-11"
            variant="outline"
            onClick={() => setPage(page - 1)}
          >
            Précédent
          </Button>
        )}
        {groups.size === 20 && (
          <Button
            className="min-h-11"
            variant="outline"
            onClick={() => setPage(page + 1)}
          >
            Suivant
          </Button>
        )}
      </div>
    </div>
  );
}
