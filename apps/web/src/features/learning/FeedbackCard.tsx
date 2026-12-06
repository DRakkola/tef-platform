import { useContext, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  QueryClient,
  QueryClientContext,
  QueryClientProvider,
  useMutation,
  useQuery,
} from "@tanstack/react-query";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
} from "@/components/ui/sheet";
import { accessSchema, request, useRefreshLearning } from "./api";
import { formatCreditCount } from "./usageLabels";
const jobSchema = z.object({
  id: z.string(),
  feature: z.string(),
  entity_id: z.string(),
  status: z.string(),
  error_code: z.string().nullable(),
  result_id: z.string().nullable(),
  updated_at: z.string(),
});
function FeedbackCardInner({
  submissionId,
  feature = "ai_writing",
}: {
  submissionId: string;
  feature?: "ai_writing" | "ai_speaking";
}) {
  const resource =
    feature === "ai_writing"
      ? `/writing/submissions/${submissionId}/automated-feedback`
      : `/speaking/sessions/${submissionId}/automated-feedback`;
  const [open, setOpen] = useState(false);
  const refresh = useRefreshLearning();
  const access = useQuery({
    queryKey: ["learning", "access", feature, submissionId],
    queryFn: () => request(accessSchema, `${resource}/access`),
    retry: false,
  });
  const job = useQuery({
    queryKey: ["learning", "feedback", feature, submissionId],
    queryFn: () => request(jobSchema.nullable(), resource),
    refetchInterval: (query) =>
      ["queued", "processing"].includes(query.state.data?.status || "")
        ? 3000
        : false,
    retry: false,
  });
  const start = useMutation({
    mutationFn: (confirmed: boolean) =>
      request(jobSchema, resource, {
        method: "POST",
        body: JSON.stringify({ confirmed }),
      }),
    onSuccess: () => {
      setOpen(false);
      void job.refetch();
      void refresh();
    },
  });
  const decision = access.data;
  const status = start.data?.status || job.data?.status;
  const pending = ["queued", "processing"].includes(
    job.data?.status || status || "",
  );
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          {feature === "ai_speaking"
            ? "Votre évaluation orale IA"
            : "Votre correction automatique"}
        </CardTitle>
        <CardDescription>
          {pending
            ? "Votre activité est en cours de traitement. Vous pouvez continuer votre plan."
            : job.data?.status === "completed"
              ? "Votre correction est prête. Actualisez le résultat si nécessaire."
              : feature === "ai_writing"
                ? "Une analyse asynchrone de vos critères d’écriture, avec une source clairement identifiée."
                : "Une analyse de vos productions orales enregistrées, avec une source clairement identifiée."}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {access.isError && !pending && job.data?.status !== "completed" && (
          <Alert variant="destructive">
            <AlertTitle>Conditions d’accès indisponibles</AlertTitle>
            <AlertDescription>
              <Button
                variant="outline"
                className="mt-2 min-h-11"
                onClick={() => void access.refetch()}
              >
                Réessayer
              </Button>
            </AlertDescription>
          </Alert>
        )}
        {decision && !pending && job.data?.status !== "completed" && (
          <p className="text-sm text-muted-foreground">
            {!decision.enabled
              ? "Le service de correction automatique est indisponible."
              : decision.covered_by_session
                ? "Le retour de cette séance est compris."
                : decision.credit_cost
                  ? `${formatCreditCount(decision.credit_cost)} pour cette ${feature === "ai_speaking" ? "évaluation orale" : "correction écrite"} · solde admissible de ${formatCreditCount(decision.credit_balance)}.`
                  : feature === "ai_writing" &&
                      decision.remaining === 0 &&
                      (decision.pack_remaining ?? 0) > 0
                    ? "Cette correction utilise une unité de votre Pack Urgence IA."
                    : !decision.remaining &&
                        (decision.referral_remaining ?? 0) > 0
                      ? "Cette activité utilise un accès obtenu par parrainage."
                      : decision.allowed
                        ? "Correction incluse dans votre accès disponible."
                        : "Aucune correction disponible pour cette activité."}
          </p>
        )}
        {job.data?.status === "failed" && (
          <Alert>
            <AlertTitle>Correction interrompue</AlertTitle>
            <AlertDescription>
              Votre activité est conservée. L’allocation réservée a été
              restaurée ; vous pouvez réessayer.
            </AlertDescription>
          </Alert>
        )}
        {start.isError && (
          <Alert variant="destructive">
            <AlertTitle>Correction non demandée</AlertTitle>
            <AlertDescription>{start.error.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
      <CardFooter className="flex flex-wrap gap-3">
        {!pending && job.data?.status !== "completed" && (
          <Button
            className="min-h-11"
            disabled={!decision?.allowed || start.isPending}
            onClick={() =>
              decision?.requires_confirmation
                ? setOpen(true)
                : start.mutate(false)
            }
          >
            {feature === "ai_speaking"
              ? "Demander l’évaluation"
              : "Demander la correction"}
          </Button>
        )}
        <Button asChild variant="outline" className="min-h-11">
          <Link to="/teachers">Trouver un enseignant</Link>
        </Button>
        <Button asChild variant="ghost" className="min-h-11">
          <Link to="/dashboard">Continuer mon plan</Link>
        </Button>
      </CardFooter>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="bottom" className="mx-auto max-w-xl rounded-t-2xl">
          <SheetHeader>
            <SheetTitle>
              Utiliser {formatCreditCount(decision?.credit_cost ?? 0)} pour{" "}
              {feature === "ai_speaking"
                ? "cette évaluation"
                : "cette correction"}{" "}
              ?
            </SheetTitle>
            <SheetDescription>
              Votre solde est de {decision?.credit_balance} crédits. Le coût est
              réservé pour cette activité et restauré si le traitement échoue.
            </SheetDescription>
          </SheetHeader>
          <SheetFooter>
            <Button
              className="min-h-11"
              disabled={start.isPending}
              onClick={() => start.mutate(true)}
            >
              Confirmer et demander
            </Button>
            <Button
              variant="outline"
              className="min-h-11"
              onClick={() => setOpen(false)}
            >
              Plus tard
            </Button>
          </SheetFooter>
        </SheetContent>
      </Sheet>
    </Card>
  );
}
export function FeedbackCard({
  submissionId,
  sessionId,
}: {
  submissionId?: string;
  sessionId?: string;
}) {
  const existing = useContext(QueryClientContext);
  const client = useMemo(
    () => new QueryClient({ defaultOptions: { queries: { retry: false } } }),
    [],
  );
  return existing ? (
    <FeedbackCardInner
      submissionId={submissionId || sessionId || ""}
      feature={sessionId ? "ai_speaking" : "ai_writing"}
    />
  ) : (
    <QueryClientProvider client={client}>
      <FeedbackCardInner
        submissionId={submissionId || sessionId || ""}
        feature={sessionId ? "ai_speaking" : "ai_writing"}
      />
    </QueryClientProvider>
  );
}
