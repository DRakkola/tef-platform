import { useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Download, Gift } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MicroFeedbackWidget } from "@/features/feedback/MicroFeedbackWidget";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import {
  request,
  referralRedemptionSchema,
  referralsSchema,
  type ReferralRate,
} from "./api";
import { Frame, Pending, Failure, Pager } from "./Shared";
import { formatCreditCount } from "./usageLabels";

export function ReferralPage() {
  return (
    <Frame title="Inviter et apprendre ensemble">
      <ReferralPanel />
      <div className="flex justify-end">
        <MicroFeedbackWidget inline />
      </div>
    </Frame>
  );
}

const milestoneStatus: Record<string, string> = {
  credited: "Bonus attribué",
  cap_reached: "Plafond mensuel atteint",
  rejected: "Invitation non admissible",
};

const activities = {
  exercises: {
    label: "Questions de pratique",
    description: "Questions supplémentaires de compréhension.",
    path: "/practice",
  },
  mock_tests: {
    label: "Test blanc CE + CO",
    description: "Compréhension écrite et compréhension orale.",
    path: "/assessments?type=mixed",
  },
  full_mock_tests: {
    label: "Test blanc complet · CE + CO + EE + EO",
    description:
      "Un test CE + CO, deux corrections écrites IA (une par section A et B) et une évaluation orale IA (sections A et B). Chaque épreuve s’ouvre séparément.",
  },
  ai_writing: {
    label: "Correction écrite IA",
    description: "Une correction pour une production de la section A ou B.",
    path: "/writing",
  },
  ai_speaking: {
    label: "Évaluation orale IA",
    description:
      "Une simulation évaluée des sections A et B. Le temps de conversation en direct suit son propre quota.",
    path: "/speaking?mode=evaluation",
  },
} satisfies Record<
  ReferralRate["feature"],
  { label: string; description: string; path?: string }
>;

function ReferralShare({ link }: { link: string }) {
  const inputId = useId();
  const [copyMessage, setCopyMessage] = useState("");
  const qr = useQuery({
    queryKey: ["referral-qr", link],
    queryFn: async () => {
      const { toDataURL } = await import("qrcode");
      return toDataURL(link, {
        width: 256,
        margin: 4,
        errorCorrectionLevel: "M",
      });
    },
    staleTime: Infinity,
    retry: false,
  });

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(link);
      setCopyMessage("Lien d’invitation copié.");
    } catch {
      setCopyMessage("Sélectionnez le lien pour le copier manuellement.");
    }
  }

  return (
    <div className="grid gap-4 rounded-xl border bg-surface-muted p-4 sm:grid-cols-[auto_minmax(0,1fr)] sm:items-center">
      {qr.data ? (
        <img
          src={qr.data}
          width={128}
          height={128}
          alt="QR code du lien d’invitation"
          className="rounded-md bg-white"
        />
      ) : (
        <p className="text-sm text-muted-foreground">
          {qr.isError ? "QR code indisponible." : "Création du QR code…"}
        </p>
      )}
      <div className="min-w-0 space-y-2">
        <Label htmlFor={inputId}>Lien à partager</Label>
        <Input
          id={inputId}
          readOnly
          value={link}
          onFocus={(event) => event.target.select()}
        />
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" className="min-h-11" onClick={copyLink}>
            <Copy aria-hidden="true" /> Copier le lien
          </Button>
          {qr.data && (
            <Button asChild variant="outline" className="min-h-11">
              <a href={qr.data} download="prep-your-tef-parrainage.png">
                <Download aria-hidden="true" /> Télécharger le QR code
              </a>
            </Button>
          )}
        </div>
        {copyMessage && (
          <p role="status" className="text-sm">
            {copyMessage}
          </p>
        )}
      </div>
    </div>
  );
}

function RedeemButton({
  rate,
  canRedeem,
  onRedeemed,
}: {
  rate: ReferralRate;
  canRedeem: boolean;
  onRedeemed: (feature: ReferralRate["feature"]) => void;
}) {
  const requestId = useRef<string | null>(null);
  const [open, setOpen] = useState(false);
  const client = useQueryClient();
  const activity = activities[rate.feature];
  const redeem = useMutation({
    mutationFn: (id: string) =>
      request(referralRedemptionSchema, "/students/me/referrals/redeem", {
        method: "POST",
        body: JSON.stringify({ feature: rate.feature, request_id: id }),
      }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["learning"] }),
        client.invalidateQueries({ queryKey: ["billing"] }),
      ]);
      setOpen(false);
      requestId.current = null;
      onRedeemed(rate.feature);
    },
  });

  function changeOpen(next: boolean) {
    if (redeem.isPending) return;
    if (next) {
      redeem.reset();
      requestId.current ??= crypto.randomUUID();
    }
    setOpen(next);
  }

  return (
    <AlertDialog open={open} onOpenChange={changeOpen}>
      <AlertDialogTrigger asChild>
        <Button
          variant="outline"
          className="min-h-11"
          disabled={!canRedeem}
          aria-label={`Convertir · ${activity.label} · ${formatCreditCount(rate.cost)}`}
        >
          Convertir
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent className="w-[calc(100%-2rem)] rounded-xl">
        <AlertDialogHeader>
          <AlertDialogTitle>
            Utiliser {formatCreditCount(rate.cost)} de parrainage ?
          </AlertDialogTitle>
          <AlertDialogDescription>
            {activity.label}. L’accès expire à la date d’expiration la plus
            proche parmi les crédits utilisés. Vos quotas inclus et les
            avantages du Pack Urgence IA sont utilisés en premier lorsqu’ils
            s’appliquent.
          </AlertDialogDescription>
        </AlertDialogHeader>
        {redeem.isError && (
          <p role="alert" className="text-sm text-destructive">
            {redeem.error.message}
          </p>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel className="min-h-11" disabled={redeem.isPending}>
            Annuler
          </AlertDialogCancel>
          <Button
            className="min-h-11"
            disabled={redeem.isPending}
            onClick={() => {
              if (requestId.current) redeem.mutate(requestId.current);
            }}
          >
            {redeem.isPending ? "Conversion…" : "Confirmer la conversion"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

export function ReferralPanel() {
  const [page, setPage] = useState(1);
  const [redeemed, setRedeemed] = useState<ReferralRate["feature"] | null>(
    null,
  );
  const query = useQuery({
    queryKey: ["learning", "referrals", page],
    queryFn: () =>
      request(
        referralsSchema,
        `/students/me/referrals?page=${page}&page_size=20`,
      ),
    retry: false,
  });

  if (query.isPending) return <Pending />;
  if (query.isError) {
    return (
      <Failure
        message="Le parrainage n’a pas pu être chargé."
        retry={() => void query.refetch()}
      />
    );
  }

  const data = query.data;
  const shareLink =
    data.share_path?.startsWith("/") &&
    !data.share_path.startsWith("//") &&
    !data.share_path.includes("\\")
      ? new URL(data.share_path, window.location.origin).href
      : null;

  return (
    <Card>
      <CardHeader>
        <span className="icon-box icon-box-lg icon-box-accent mb-2">
          <Gift className="size-5" aria-hidden="true" />
        </span>
        <CardTitle as="h2">Inviter un ami</CardTitle>
        <CardDescription>
          {data.enabled
            ? `Recevez chacun ${data.reward_per_referral} crédits de parrainage quand votre ami vérifie son adresse courriel, termine son diagnostic et pratique sur trois jours distincts.`
            : "Le parrainage sera disponible prochainement."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {data.enabled && (
          <>
            {shareLink && <ReferralShare key={shareLink} link={shareLink} />}
            <div className="rounded-xl border bg-surface-muted p-4">
              <p className="font-semibold tabular-nums">
                {data.credits_earned_this_month} / {data.monthly_cap} crédits
                gagnés ce mois-ci
              </p>
              <p className="mt-1 text-sm text-muted-foreground">
                Chaque bonus est valable {data.reward_days} jours. Le plafond
                mensuel s’applique à vos invitations.
              </p>
            </div>
          </>
        )}
        {data.welcome_rewarded && (
          <p className="text-sm font-medium">
            Vous avez reçu votre bonus de bienvenue.
          </p>
        )}
        {(data.enabled || data.balance > 0 || data.allowances.length > 0) && (
          <>
            {data.rates.length > 0 && (
              <section
                aria-labelledby="referral-conversion"
                className="space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 id="referral-conversion" className="font-semibold">
                    Convertir mes crédits
                  </h3>
                  <Badge variant="secondary" className="tabular-nums">
                    {formatCreditCount(data.balance)} disponibles
                  </Badge>
                </div>
                {redeemed && (
                  <p role="status" className="text-sm font-medium">
                    Conversion réussie · {activities[redeemed].label}.
                  </p>
                )}
                {data.enabled && data.balance === 0 && (
                  <p className="text-sm text-muted-foreground">
                    Votre prochaine invitation validée alimentera ce solde.
                  </p>
                )}
                <ul className="divide-y overflow-hidden rounded-xl border">
                  {data.rates.map((rate) => (
                    <li
                      key={rate.feature}
                      className="grid items-center gap-3 p-4 sm:grid-cols-[minmax(0,1fr)_auto]"
                    >
                      <div className="space-y-1">
                        <p className="font-semibold">
                          {activities[rate.feature].label}
                        </p>
                        <p className="text-sm text-muted-foreground">
                          {activities[rate.feature].description}
                        </p>
                        <p className="text-sm font-medium">
                          {formatCreditCount(rate.cost)}
                          {" · "}
                          {rate.feature === "exercises"
                            ? `${rate.units} questions`
                            : "1 accès"}
                          {!rate.available && " · Indisponible actuellement"}
                        </p>
                      </div>
                      <div>
                        <RedeemButton
                          rate={rate}
                          canRedeem={
                            rate.available && data.balance >= rate.cost
                          }
                          onRedeemed={setRedeemed}
                        />
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {data.allowances.length > 0 && (
              <section
                aria-labelledby="referral-allowances"
                className="space-y-3"
              >
                <h3 id="referral-allowances" className="font-semibold">
                  Accès obtenus par conversion
                </h3>
                <ul className="divide-y overflow-hidden rounded-xl border">
                  {data.allowances.map((allowance) => {
                    const activity = activities[allowance.feature];
                    return (
                      <li
                        key={allowance.feature}
                        className="flex flex-wrap items-center justify-between gap-2 p-4"
                      >
                        <div className="space-y-1">
                          <p className="font-semibold">{activity.label}</p>
                          <p className="text-sm text-muted-foreground">
                            {allowance.units}{" "}
                            {allowance.feature === "exercises"
                              ? "questions disponibles"
                              : allowance.units === 1
                                ? "accès disponible"
                                : "accès disponibles"}
                            {" · Prochaine expiration le "}
                            {new Date(allowance.next_expiry).toLocaleDateString(
                              "fr-CA",
                              { dateStyle: "medium" },
                            )}
                          </p>
                        </div>
                        {"path" in activity && (
                          <Button
                            asChild
                            variant="outline"
                            className="min-h-11"
                          >
                            <Link
                              to={activity.path}
                              aria-label={`Ouvrir · ${activity.label}`}
                            >
                              Ouvrir
                            </Link>
                          </Button>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </section>
            )}
          </>
        )}
        {(data.enabled || data.items.length > 0) && (
          <section aria-labelledby="referral-history" className="space-y-3">
            <h3 id="referral-history" className="text-sm font-semibold">
              Suivi des invitations
            </h3>
            {data.items.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Aucune invitation attribuée pour le moment.
              </p>
            ) : (
              <ul className="divide-y rounded-xl border">
                {data.items.map((item) => (
                  <li key={item.id} className="space-y-2 p-4">
                    <Badge
                      variant={
                        item.status === "credited" ? "success" : "secondary"
                      }
                    >
                      {milestoneStatus[item.status] ?? "Activation en cours"}
                    </Badge>
                    <p className="text-sm text-muted-foreground">
                      Courriel {item.email_verified ? "vérifié" : "en attente"}{" "}
                      · Diagnostic{" "}
                      {item.diagnostic_completed ? "terminé" : "en attente"} ·
                      Pratique {Math.min(item.practice_days, 3)}/3 jours
                    </p>
                    {item.invitee_reward_credits > 0 && (
                      <p className="text-sm text-muted-foreground">
                        Votre ami a reçu{" "}
                        {formatCreditCount(item.invitee_reward_credits)}.
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            )}
            <Pager page={page} total={data.total} onPage={setPage} />
          </section>
        )}
      </CardContent>
    </Card>
  );
}
