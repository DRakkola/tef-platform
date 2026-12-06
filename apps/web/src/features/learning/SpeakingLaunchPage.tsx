import { useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { Mic, Users, GraduationCap } from "lucide-react";
import { Button } from "@/components/ui/button";
import { MicroFeedbackWidget } from "@/features/feedback/MicroFeedbackWidget";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
} from "@/components/ui/sheet";
import { accessSchema, request } from "./api";
import {
  formatCreditCount,
  formatOralTime,
  oralMinutesRule,
} from "./usageLabels";
import { Frame, Pending, Failure } from "./Shared";
export function SpeakingLaunchPage() {
  const [params] = useSearchParams();
  const scenarioId = z.string().uuid().catch("").parse(params.get("scenario"));
  const scenario = useQuery({
    queryKey: ["learning", "scenario", scenarioId],
    queryFn: () =>
      request(
        z.object({
          id: z.string(),
          title: z.string(),
          document_title: z.string(),
          document_content: z.string(),
        }),
        `/students/me/speaking-scenarios/${scenarioId}`,
      ),
    enabled: Boolean(scenarioId),
    retry: false,
  });
  const navigate = useNavigate();
  const key = useRef(crypto.randomUUID());
  const [open, setOpen] = useState(false);
  const access = useQuery({
    queryKey: ["learning", "access", "ai_oral_practice"],
    queryFn: () =>
      request(accessSchema, "/students/me/access/ai_oral_practice"),
    retry: false,
  });
  const start = useMutation({
    mutationFn: (confirmed: boolean) =>
      request(z.object({ id: z.string() }), "/speaking/sessions", {
        method: "POST",
        body: JSON.stringify({
          scenario_id: scenarioId || undefined,
          session_type: "ai",
          duration_minutes: 25,
          topic: "Expression orale — entraînement",
          request_key: key.current,
          confirm_credit_spend: confirmed,
        }),
      }),
    onSuccess: (session) => navigate(`/speaking/sessions/${session.id}`),
    onError: () => {
      setOpen(false);
      void access.refetch();
    },
  });
  const decision = access.data;
  const usesMinutes = decision?.feature === "ai_oral_practice";
  const packMinutes = usesMinutes ? (decision.pack_remaining ?? 0) : 0;
  const timeAvailable = (decision?.remaining ?? 0) + packMinutes;
  return (
    <Frame
      title="Expression orale"
      description="Entraînez-vous à parler en français avec un interlocuteur IA."
    >
      {access.isPending ? (
        <Pending />
      ) : access.isError || !decision ? (
        <Failure retry={() => void access.refetch()} />
      ) : (
        <>
          <Card className="rounded-3xl">
            <CardHeader>
              <Mic className="mb-3 size-7" aria-hidden="true" />
              <CardTitle>
                {scenario.data?.title ||
                  "Pratiquer avec un interlocuteur automatique"}
              </CardTitle>
              <CardDescription>
                Préparez votre microphone et votre casque. La session utilise
                une connexion audio en direct. Votre évaluation arrive après la
                session.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {scenario.data && (
                <article className="mb-4 whitespace-pre-wrap rounded-xl bg-muted/30 p-4">
                  <p className="font-medium">{scenario.data.document_title}</p>
                  {scenario.data.document_content}
                </article>
              )}
              {!decision.enabled ? (
                <p className="text-sm text-muted-foreground">
                  Le service oral automatique sera disponible prochainement.
                </p>
              ) : usesMinutes ? (
                <div className="space-y-1 rounded-xl border bg-muted/25 p-4 text-sm">
                  <p className="font-semibold">
                    {decision.unlimited
                      ? "Temps de conversation illimité"
                      : timeAvailable
                        ? `${formatOralTime(timeAvailable)} de conversation disponible`
                        : "Quota de conversation épuisé"}
                  </p>
                  <p className="text-muted-foreground">
                    {packMinutes
                      ? `${formatOralTime(decision.remaining ?? 0)} incluses dans votre formule · ${formatOralTime(packMinutes)} dans le Pack Urgence IA.`
                      : oralMinutesRule}
                  </p>
                  <p className="text-muted-foreground">
                    {decision.allowed
                      ? "Le retour de séance est compris."
                      : decision.reset_at
                        ? "Consultez la date de renouvellement de votre quota dans Crédits."
                        : "Consultez les formules pour obtenir plus de temps."}
                  </p>
                </div>
              ) : (
                <p className="text-sm">
                  {decision.credit_cost
                    ? `${formatCreditCount(decision.credit_cost)} pour cette séance et son évaluation · solde admissible de ${formatCreditCount(decision.credit_balance)}.`
                    : "Cette séance est comprise dans votre accès."}
                </p>
              )}
            </CardContent>
            <CardFooter className="flex flex-wrap gap-3">
              <Button
                className="min-h-11"
                disabled={!decision.allowed || start.isPending}
                onClick={() =>
                  !usesMinutes && decision.requires_confirmation
                    ? setOpen(true)
                    : start.mutate(false)
                }
              >
                {start.isPending ? "Préparation…" : "Préparer ma session"}
              </Button>
              <Button asChild variant="outline" className="min-h-11">
                <Link to="/teachers">Réserver avec un enseignant</Link>
              </Button>
              <Button asChild variant="outline" className="min-h-11">
                <Link to="/billing?section=credits">
                  Voir mes quotas et crédits
                </Link>
              </Button>
            </CardFooter>
          </Card>
          <section
            aria-label="Autres façons de pratiquer l’oral"
            className="grid gap-4 md:grid-cols-2"
          >
            <Card>
              <CardHeader>
                <Users className="mb-2 size-5" aria-hidden="true" />
                <CardTitle>Entre apprenants</CardTitle>
                <CardDescription>
                  Une conversation audio anonyme pour pratiquer le français avec
                  un autre candidat.
                </CardDescription>
              </CardHeader>
              <CardFooter>
                <Button asChild variant="outline" className="min-h-11">
                  <Link to="/practice-pool">Trouver un partenaire</Link>
                </Button>
              </CardFooter>
            </Card>
            <Card>
              <CardHeader>
                <GraduationCap className="mb-2 size-5" aria-hidden="true" />
                <CardTitle>Avec un enseignant</CardTitle>
                <CardDescription>
                  Choisissez un professeur et un créneau pour travailler vos
                  priorités ensemble.
                </CardDescription>
              </CardHeader>
              <CardFooter>
                <Button asChild variant="outline" className="min-h-11">
                  <Link to="/teachers">Voir les professeurs</Link>
                </Button>
              </CardFooter>
            </Card>
          </section>
          {start.isError && (
            <Failure
              retry={() => start.reset()}
              message={start.error.message}
            />
          )}
          {!usesMinutes && (
            <Sheet open={open} onOpenChange={setOpen}>
              <SheetContent
                side="bottom"
                className="mx-auto max-w-xl rounded-t-2xl"
              >
                <SheetHeader>
                  <SheetTitle>
                    Utiliser {formatCreditCount(decision.credit_cost)} pour
                    cette séance ?
                  </SheetTitle>
                  <SheetDescription>
                    Ce montant couvre la séance et son évaluation. Solde
                    admissible de {formatCreditCount(decision.credit_balance)}.
                  </SheetDescription>
                </SheetHeader>
                <SheetFooter>
                  <Button
                    className="min-h-11"
                    disabled={start.isPending}
                    onClick={() => start.mutate(true)}
                  >
                    Confirmer et préparer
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
          )}
        </>
      )}
      <div className="flex justify-end">
        <MicroFeedbackWidget inline />
      </div>
    </Frame>
  );
}
