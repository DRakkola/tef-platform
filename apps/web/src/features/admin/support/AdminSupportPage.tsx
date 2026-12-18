import { MicroFeedbackWidget } from "@/features/feedback/MicroFeedbackWidget";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Inbox, CircleAlert, Clock, Save, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogTrigger,
  DialogContent,
  DialogHeader,
  DialogDescription,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { AdminLayout } from "../AdminLayout";
import { dateLabel, useData, useAction } from "../operations/data";
import {
  Choice,
  Grid,
  Notice,
  Pager,
  Pair,
  Panel,
  Stats,
} from "../operations/shared";

const statuses = {
  open: "Ouvert",
  in_progress: "En cours",
  waiting_user: "En attente de réponse",
  resolved: "Résolu",
  closed: "Fermé",
};
const priorities = {
  low: "Basse",
  medium: "Moyenne",
  high: "Haute",
  urgent: "Urgente",
};
const update = z.object({
  status: z.enum(["open", "in_progress", "waiting_user", "resolved", "closed"]),
  priority: z.enum(["low", "medium", "high", "urgent"]),
  internal_notes: z.string().max(10000),
});
const ticket = update.extend({
  id: z.string(),
  subject: z.string(),
  category: z.string(),
  description: z.string(),
  created_at: z.string(),
  internal_notes: z.string().nullish(),
});
const path = "/admin/support/tickets";
type Ticket = z.infer<typeof ticket>;

function Triage({ item, onSaved }: { item: Ticket; onSaved: () => void }) {
  const [open, show] = useState(false);
  const action = useAction();
  const { register, handleSubmit, setValue, control, reset, formState } =
    useForm({
      resolver: zodResolver(update),
      defaultValues: {
        status: item.status,
        priority: item.priority,
        internal_notes: item.internal_notes ?? "",
      },
    });
  const values = useWatch({ control });
  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        if (action.isPending) return;
        if (v) {
          action.reset();
          reset({
            status: item.status,
            priority: item.priority,
            internal_notes: item.internal_notes ?? "",
          });
        }
        show(v);
      }}
    >
      <DialogTrigger asChild>
        <Button
          variant="link"
          className="h-auto p-0 text-left whitespace-normal break-words max-w-[32ch]"
        >
          {item.subject}
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle className="break-words pr-5">{item.subject}</DialogTitle>
          <DialogDescription>
            {item.category} · {item.id}
          </DialogDescription>
        </DialogHeader>
        <p className="whitespace-pre-wrap break-words border-y py-4 text-sm">
          {item.description}
        </p>
        <form
          className="space-y-4"
          onSubmit={handleSubmit((body) =>
            action.mutate(
              { path: path + "/" + item.id, method: "PATCH", body },
              {
                onSuccess: () => {
                  show(false);
                  onSaved();
                },
              },
            ),
          )}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <Choice
              label="Statut"
              options={statuses}
              value={values.status ?? item.status}
              set={(v) =>
                setValue("status", update.shape.status.parse(v), {
                  shouldDirty: true,
                })
              }
            />
            <Choice
              label="Priorité"
              options={priorities}
              value={values.priority ?? item.priority}
              set={(v) =>
                setValue("priority", update.shape.priority.parse(v), {
                  shouldDirty: true,
                })
              }
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ticket-notes">Notes internes</Label>
            <Textarea
              id="ticket-notes"
              aria-describedby="notes-help"
              rows={5}
              maxLength={10000}
              className="border rounded-lg"
              {...register("internal_notes")}
            />
            <p className="text-xs text-muted-foreground" id="notes-help">
              Ces notes sont réservées à l’équipe et ne sont pas envoyées à
              l’utilisateur.
            </p>
          </div>
          {action.error && <Notice error>{action.error.message}</Notice>}
          <DialogFooter>
            <Button disabled={action.isPending || !formState.isDirty}>
              <Save />
              Enregistrer les modifications
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
export function AdminSupportPage() {
  const [status, filter] = useState("all");
  const [priority, rank] = useState("all");
  const [page, setPage] = useState(1);
  const [saved, notify] = useState("");
  const params = new URLSearchParams({
    limit: "21",
    offset: String((page - 1) * 20),
  });
  if (status !== "all") params.set("status", status);
  if (priority !== "all") params.set("priority", priority);
  const query = useData(path + "?" + params, z.array(ticket));
  const items = query.data?.slice(0, 20);
  const active = items?.filter(
    (t) => t.status !== "closed" && t.status !== "resolved",
  );
  return (
    <AdminLayout headerTitle="Support et incidents">
      <div className="admin-operations min-w-0 space-y-4">
        <div className="pilot-tools">
          <div
            className="pilot-segments"
            role="group"
            aria-label="Statut des tickets"
          >
            {Object.entries({ all: "Tous", ...statuses }).map(([key, name]) => (
              <Button
                key={key}
                variant="ghost"
                aria-pressed={status === key}
                onClick={() => {
                  filter(key);
                  setPage(1);
                  notify("");
                }}
              >
                {name}
              </Button>
            ))}
          </div>
          <Button
            variant="outline"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            <RefreshCw />
            Actualiser
          </Button>
        </div>
        <Stats
          items={[
            ["Tickets affichés", items?.length ?? "—", Inbox, "Page " + page],
            ["À traiter", active?.length ?? "—", Clock, "Sur cette page"],
            [
              "Urgents",
              active?.filter((t) => t.priority === "urgent").length ?? "—",
              CircleAlert,
              "Parmi ceux à traiter",
            ],
          ]}
        />
        <Panel
          title="Demandes de support"
          hint="Sélectionnez un sujet pour modifier la priorité, le statut ou les notes internes."
          actions={
            <Choice
              label="Priorité"
              options={{ all: "Toutes", ...priorities }}
              value={priority}
              set={(v) => {
                rank(v);
                setPage(1);
                notify("");
              }}
            />
          }
        >
          {saved && (
            <p className="text-sm" role="status">
              Modifications enregistrées · {saved}
            </p>
          )}
          {query.error ? (
            <Notice error>
              Les tickets sont indisponibles. Réessayez avec Actualiser.
            </Notice>
          ) : !items ? (
            <Skeleton className="h-44" />
          ) : (
            <>
              <Grid
                stack
                head={[
                  "Sujet",
                  "Catégorie",
                  "Priorité",
                  "Statut",
                  "Création UTC",
                ]}
                rows={items.map((item) => [
                  <Triage
                    key={item.id}
                    item={item}
                    onSaved={() => notify(item.subject)}
                  />,
                  item.category,
                  <span
                    key="priority"
                    className="pilot-status"
                    data-alert={["high", "urgent"].includes(item.priority)}
                    data-muted={item.priority === "low"}
                  >
                    {priorities[item.priority]}
                  </span>,
                  statuses[item.status],
                  <Pair
                    key="date"
                    title={dateLabel(item.created_at)}
                    detail={item.created_at.slice(11, 16)}
                  />,
                ])}
              />
              <Pager
                page={page}
                set={(p) => {
                  setPage(p);
                  notify("");
                }}
                more={query.data?.length === 21}
              />
            </>
          )}
        </Panel>
        <div className="flex justify-end">
          <MicroFeedbackWidget inline />
        </div>
      </div>
    </AdminLayout>
  );
}
