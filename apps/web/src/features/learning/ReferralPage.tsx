import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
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
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ["learning", "referrals", page],
    queryFn: () =>
      request(
        referralsSchema,
        `/students/me/referrals?page=${page}&page_size=20`,
      ),
    retry: false,
  });
  return (
    <Frame title="Inviter et apprendre ensemble">
      {query.isPending ? (
        <Pending />
      ) : query.isError || !query.data ? (
        <Failure retry={() => void query.refetch()} />
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle>
                {query.data.enabled
                  ? "Votre lien de parrainage"
                  : "Le parrainage sera disponible prochainement"}
              </CardTitle>
              <CardDescription>
                5 crédits après vérification de l’adresse e-mail, diagnostic
                terminé et pratique sur trois jours distincts. Maximum 20
                crédits par mois, valables 90 jours pour les corrections
                automatiques.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {query.data.share_path && (
                <>
                  <Label htmlFor="referral-link">Lien à partager</Label>
                  <Input
                    id="referral-link"
                    readOnly
                    value={
                      new URL(query.data.share_path, window.location.origin)
                        .href
                    }
                    onFocus={(event) => event.target.select()}
                    className="min-h-11"
                  />
                </>
              )}
              <p>
                {query.data.credits_earned_this_month}/{query.data.monthly_cap}{" "}
                crédits gagnés ce mois-ci
              </p>
            </CardContent>
          </Card>
          {query.data.items.map((item) => (
            <Card key={item.id}>
              <CardHeader>
                <CardTitle className="text-base">
                  Invitation ·{" "}
                  {item.status === "credited"
                    ? "Bonus attribué"
                    : item.status === "cap_reached"
                      ? "Plafond mensuel atteint"
                      : "Activation en cours"}
                </CardTitle>
                <CardDescription>
                  Adresse vérifiée :{" "}
                  {item.email_verified ? "oui" : "en attente"} · Diagnostic :{" "}
                  {item.diagnostic_completed ? "terminé" : "en attente"} ·
                  Pratique : {item.practice_days}/3 jours
                </CardDescription>
              </CardHeader>
            </Card>
          ))}
          <Pager page={page} total={query.data.total} onPage={setPage} />
        </>
      )}
    </Frame>
  );
}
