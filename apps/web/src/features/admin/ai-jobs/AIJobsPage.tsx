import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, RefreshCw, RotateCcw } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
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
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { AdminLayout } from "../AdminLayout";
import { BankError, BankPagination } from "../questions/bank/BankFeedback";
import {
  listAIJobs,
  manageAIJob,
  type AIJob,
  type JobAction,
  type JobKind,
  type JobStatus,
} from "./api";

const kindLabels = {
  listening_audio: "Audio d’écoute",
  question_generation: "Génération de questions",
  writing_feedback: "Correction écrite",
  speaking_feedback: "Évaluation orale",
} satisfies Record<JobKind, string>;
const statusLabels = {
  queued: "En attente",
  running: "En cours",
  succeeded: "Terminée",
  failed: "En échec",
  cancelled: "Annulée",
} satisfies Record<JobStatus, string>;
const statusStyle = {
  queued: "bg-muted text-foreground",
  running: "bg-[#dcecfa] text-[#0a1530]",
  succeeded: "bg-[#d9f3e1] text-[#0a1530]",
  failed: "bg-[#fde0ec] text-[#0a1530]",
  cancelled: "bg-muted text-muted-foreground",
} satisfies Record<JobStatus, string>;
const timestamp = new Intl.DateTimeFormat("fr-CA", {
  dateStyle: "medium",
  timeStyle: "short",
});

function JobTime({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-muted-foreground">{label}</dt>
      <dd>
        <time dateTime={value}>{timestamp.format(new Date(value))}</time>
      </dd>
    </div>
  );
}

type Selection = { job: AIJob; action: JobAction };

function JobRow({
  job,
  busy,
  onAction,
}: {
  job: AIJob;
  busy: boolean;
  onAction: (selection: Selection) => void;
}) {
  const href =
    job.kind === "listening_audio"
      ? `/admin/media?tab=listening&stimulus=${job.target_id}`
      : job.kind === "question_generation" && job.status === "succeeded"
        ? `/admin/questions/generate?job=${job.id}`
        : null;
  return (
    <li className="grid gap-4 py-4 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-center">
      <div className="min-w-0 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="break-words font-medium text-foreground">
            {job.title}
          </h3>
          <Badge variant="secondary" className={statusStyle[job.status]}>
            {statusLabels[job.status]}
          </Badge>
        </div>
        <p className="text-sm text-muted-foreground">
          {kindLabels[job.kind]} <span aria-hidden="true">·</span>{" "}
          <code title={job.id}>{job.id.slice(0, 8)}</code>
        </p>
        <dl className="flex flex-wrap gap-x-5 gap-y-2 text-xs">
          <JobTime label="Créée" value={job.created_at} />
          {job.started_at && (
            <JobTime label="Démarrée" value={job.started_at} />
          )}
          <JobTime
            label={job.completed_at ? "Terminée" : "Dernière mise à jour"}
            value={job.completed_at ?? job.updated_at}
          />
        </dl>
        {job.error && (
          <p className="break-words text-sm text-destructive">{job.error}</p>
        )}
      </div>
      <div className="flex flex-wrap gap-2 lg:justify-end">
        {href && (
          <Button asChild variant="ghost" className="min-h-11">
            <Link to={href}>
              <ExternalLink aria-hidden="true" />
              {job.kind === "listening_audio"
                ? "Ouvrir le transcript"
                : "Voir les candidats"}
            </Link>
          </Button>
        )}
        {job.can_retry && (
          <Button
            variant="outline"
            className="min-h-11"
            disabled={busy}
            onClick={() => onAction({ job, action: "retry" })}
          >
            <RotateCcw aria-hidden="true" /> Relancer
          </Button>
        )}
        {job.can_cancel && (
          <Button
            variant="outline"
            className="min-h-11"
            disabled={busy}
            onClick={() => onAction({ job, action: "cancel" })}
          >
            Annuler la tâche
          </Button>
        )}
      </div>
    </li>
  );
}

export function AIJobsPage({embedded=false}:{embedded?:boolean}={}) {
  const client = useQueryClient();
  const [kind, setKind] = useState<JobKind | "all">("all");
  const [status, setStatus] = useState<JobStatus | "all">("all");
  const [page, setPage] = useState(1);
  const [selection, setSelection] = useState<Selection>();
  const [notice, setNotice] = useState("");
  const jobs = useQuery({
    queryKey: ["admin-ai-jobs", { kind, status, page }],
    queryFn: () => listAIJobs({ kind, status, page }),
    refetchInterval: 6000,
  });
  const manage = useMutation({
    mutationFn: ({ job, action }: Selection) => manageAIJob(job, action),
    onSuccess: (result, { job, action }) => {
      setNotice(
        action === "cancel"
          ? "Tâche annulée."
          : (result.error_message ?? "Tâche relancée."),
      );
      setPage(1);
      if (action === "retry") setStatus("all");
      void client.invalidateQueries({ queryKey: ["admin-ai-jobs"] });
      void client.invalidateQueries({
        queryKey: ["listening-transcript", job.target_id],
      });
      void client.invalidateQueries({
        queryKey: ["listening-audio-job", job.id],
      });
    },
    onError: () =>
      void client.invalidateQueries({ queryKey: ["admin-ai-jobs"] }),
  });
  const openAction = (next: Selection) => {
    manage.reset();
    setNotice("");
    setSelection(next);
  };

  const content = (
    <>
      <Card className={embedded ? "pilot-panel" : "rounded-xl shadow-none"}>
        <CardHeader className="gap-2">
          <div>
            <CardTitle as="h2" className="text-xl">Tâches IA</CardTitle>
            <CardDescription>
              Suivez les générations et les évaluations exécutées en arrière-plan.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-0 w-full space-y-1.5 sm:w-52">
              <Label htmlFor="ai-job-kind">Type de tâche</Label>
              <Select
                value={kind}
                onValueChange={(value: JobKind | "all") => {
                  setKind(value);
                  setPage(1);
                }}
              >
                <SelectTrigger id="ai-job-kind" className="min-h-11 w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">Tous les types</SelectItem>
                  {Object.entries(kindLabels).map(([key, label]) => (
                    <SelectItem key={key} value={key}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="min-w-0 w-full space-y-1.5 sm:w-44">
              <Label htmlFor="ai-job-status">Statut</Label>
              <Select
                value={status}
                onValueChange={(value: JobStatus | "all") => {
                  setStatus(value);
                  setPage(1);
                }}
              >
                <SelectTrigger id="ai-job-status" className="min-h-11 w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">Tous les statuts</SelectItem>
                  {Object.entries(statusLabels).map(([key, label]) => (
                    <SelectItem key={key} value={key}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Button
              variant="outline"
              className="min-h-11"
              disabled={jobs.isFetching}
              onClick={() => void jobs.refetch()}
            >
              <RefreshCw aria-hidden="true" /> Actualiser
            </Button>
          </div>
          {notice && (
            <Alert>
              <AlertTitle>Gestion des tâches</AlertTitle>
              <AlertDescription>{notice}</AlertDescription>
            </Alert>
          )}
          {manage.isError && <BankError error={manage.error} />}
          {jobs.isError && (
            <BankError error={jobs.error} onRetry={() => void jobs.refetch()} />
          )}
          {jobs.isPending && (
            <Skeleton aria-label="Chargement des tâches IA" className="h-28" />
          )}
          {jobs.data &&
            (jobs.data.items.length ? (
              <ul aria-label="Tâches IA" className="divide-y border-y">
                {jobs.data.items.map((job) => (
                  <JobRow
                    key={`${job.kind}:${job.id}`}
                    job={job}
                    busy={manage.isPending}
                    onAction={openAction}
                  />
                ))}
              </ul>
            ) : (
              <p className="rounded-lg border bg-muted/30 px-4 py-6 text-sm text-muted-foreground">
                Aucune tâche pour ces filtres.
              </p>
            ))}
        </CardContent>
        {jobs.data && (jobs.data.total > jobs.data.page_size || page > 1) && (
          <CardFooter className="block border-t">
            <BankPagination
              page={page}
              total={jobs.data.total}
              pageSize={jobs.data.page_size}
              onChange={setPage}
            />
          </CardFooter>
        )}
      </Card>
      <AlertDialog
        open={Boolean(selection)}
        onOpenChange={(open) => {
          if (!open) setSelection(undefined);
        }}
      >
        {selection && (
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>
                {selection.action === "retry"
                  ? "Relancer cette tâche IA ?"
                  : "Annuler cette tâche IA ?"}
              </AlertDialogTitle>
              <AlertDialogDescription>
                {selection.action === "retry"
                  ? "La relance réutilise les paramètres enregistrés et peut consommer le quota du fournisseur."
                  : "Une tâche encore en attente sera arrêtée avant l’envoi au fournisseur."}
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel className="min-h-11">Retour</AlertDialogCancel>
              <AlertDialogAction
                className="min-h-11"
                onClick={() => manage.mutate(selection)}
              >
                {selection.action === "retry"
                  ? "Relancer"
                  : "Confirmer l’annulation"}
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        )}
      </AlertDialog>
    </>
  );
  return embedded ? content : <AdminLayout headerTitle="Tâches IA">{content}</AdminLayout>;
}
