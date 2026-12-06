import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Copy, Gift } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { request, referralsSchema } from "./api";
import { Frame, Pending, Failure, Pager } from "./Shared";

export function ReferralPage() {
  return (
    <Frame title="Inviter et apprendre ensemble">
      <ReferralPanel />
    </Frame>
  );
}

const milestoneStatus: Record<string, string> = {
  credited: "Bonus attribué",
  cap_reached: "Plafond mensuel atteint",
  rejected: "Invitation non admissible",
};

export function ReferralPanel() {
  const [page, setPage] = useState(1);
  const [copyMessage, setCopyMessage] = useState("");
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

  async function copyLink() {
    if (!shareLink) return;
    try {
      await navigator.clipboard.writeText(shareLink);
      setCopyMessage("Lien d’invitation copié.");
    } catch {
      setCopyMessage("Sélectionnez le lien pour le copier manuellement.");
    }
  }

  return (
    <Card>
      <CardHeader>
        <span className="icon-box icon-box-lg icon-box-accent mb-2">
          <Gift className="size-5" aria-hidden="true" />
        </span>
        <CardTitle as="h2">Inviter un ami</CardTitle>
        <CardDescription>
          {data.enabled
            ? `Gagnez ${data.reward_per_referral} crédits IA quand un ami vérifie son adresse courriel, termine son diagnostic et pratique sur trois jours distincts.`
            : "Le parrainage sera disponible prochainement."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {data.enabled && (
          <>
            {shareLink && (
              <div className="grid gap-2">
                <Label htmlFor="referral-link">Lien à partager</Label>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Input
                    id="referral-link"
                    readOnly
                    value={shareLink}
                    onFocus={(event) => event.target.select()}
                  />
                  <Button
                    variant="outline"
                    className="min-h-11"
                    onClick={copyLink}
                  >
                    <Copy className="size-4" aria-hidden="true" />
                    Copier le lien
                  </Button>
                </div>
                {copyMessage && (
                  <p role="status" className="text-sm">
                    {copyMessage}
                  </p>
                )}
              </div>
            )}
            <div className="rounded-xl border bg-surface-muted p-4">
              <p className="font-semibold tabular-nums">
                {data.credits_earned_this_month} / {data.monthly_cap} crédits
                gagnés ce mois-ci
              </p>
              <p className="mt-1 text-sm text-muted-foreground">
                Les crédits de parrainage sont valables 90 jours pour les
                corrections et évaluations automatiques.
              </p>
            </div>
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
