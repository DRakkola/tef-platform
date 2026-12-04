import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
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
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { BankError } from "../questions/bank/BankFeedback";
import { deleteTranscript, getTranscriptRemoval } from "./listeningApi";

export function TranscriptRemovalAction({
  id,
  onRemoved,
  disabled,
}: {
  id: string;
  onRemoved: (audioCleanupFailures: number) => void;
  disabled: boolean;
}) {
  const [open, setOpen] = useState(false);
  const plan = useQuery({
    queryKey: ["listening-removal", id],
    queryFn: () => getTranscriptRemoval(id),
    enabled: open,
  });
  const remove = useMutation({
    mutationFn: (token: string) => deleteTranscript(id, token),
    onSuccess: (result) => {
      setOpen(false);
      onRemoved(result.audio_cleanup_failures);
    },
    onError: () => {
      void plan.refetch();
    },
  });

  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        if (remove.isPending) return;
        if (!next) remove.reset();
        setOpen(next);
      }}
    >
      <AlertDialogTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          className="min-h-11 text-destructive hover:text-destructive sm:ml-auto"
          disabled={disabled}
        >
          <Trash2 aria-hidden="true" /> Supprimer
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent className="w-[calc(100%-2rem)] rounded-2xl sm:rounded-2xl">
        <AlertDialogHeader>
          <AlertDialogTitle>Supprimer ce transcript ?</AlertDialogTitle>
          <AlertDialogDescription>
            Le transcript sera retiré de l’espace de travail et ses questions
            liées seront archivées.
          </AlertDialogDescription>
        </AlertDialogHeader>
        {plan.isPending ? (
          <Skeleton
            className="h-12"
            aria-label="Vérification des éléments liés"
          />
        ) : plan.isError ? (
          <BankError error={plan.error} onRetry={() => void plan.refetch()} />
        ) : (
          <div className="space-y-3">
            <p className="text-sm">
              {plan.data.linked_question_count}{" "}
              {plan.data.linked_question_count === 1
                ? "question liée"
                : "questions liées"}
              {" · "}
              {plan.data.audio_count}{" "}
              {plan.data.audio_count === 1
                ? "enregistrement lié"
                : "enregistrements liés"}
            </p>
            {plan.data.retained_audio_count > 0 && (
              <p className="text-sm text-muted-foreground">
                Les enregistrements utilisés par l’historique ou partagés avec
                d’autres documents seront conservés.
              </p>
            )}
            {plan.data.blocked_reason && (
              <Alert>
                <AlertTitle>Suppression indisponible</AlertTitle>
                <AlertDescription>{plan.data.blocked_reason}</AlertDescription>
              </Alert>
            )}
          </div>
        )}
        {remove.isError && <BankError error={remove.error} />}
        <AlertDialogFooter>
          <AlertDialogCancel className="min-h-11" disabled={remove.isPending}>
            Annuler
          </AlertDialogCancel>
          <AlertDialogAction
            className="min-h-11 bg-destructive text-white hover:bg-destructive/90"
            disabled={
              !plan.data ||
              Boolean(plan.data.blocked_reason) ||
              plan.isFetching ||
              remove.isPending
            }
            onClick={(event) => {
              event.preventDefault();
              if (plan.data) remove.mutate(plan.data.token);
            }}
          >
            {remove.isPending ? "Suppression…" : "Supprimer le transcript"}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
