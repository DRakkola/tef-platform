import { useMutation, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Zap } from "lucide-react";
import { z } from "zod";
import { apiClient } from "@/core/api";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
import { Skeleton } from "@/components/ui/skeleton";
import { formatOralTime } from "@/features/learning/usageLabels";
import { createCheckoutSession } from "../api";
import { formatPriceCents } from "../formatPrice";

const packSchema = z.object({
  price_id: z.string().uuid().nullable(),
  amount_cents: z.number().int().positive(),
  currency: z.literal("EUR"),
  oral_seconds_added: z.number().int().positive(),
  writing_corrections_added: z.number().int().positive(),
  oral_seconds_remaining: z.number().int().nonnegative(),
  writing_corrections_remaining: z.number().int().nonnegative(),
  subscription_active: z.boolean(),
  available_for_purchase: z.boolean(),
});

export function UrgencyPackCard() {
  const query = useQuery({
    queryKey: ["billing", "urgency-pack"],
    queryFn: async () =>
      packSchema.parse(await apiClient("/billing/urgency-pack")),
  });
  const purchase = useMutation({
    mutationFn: async (priceId: string) => {
      const returnUrl = `${window.location.origin}/billing?section=credits`;
      const session = await createCheckoutSession({
        price_id: priceId,
        success_url: `${returnUrl}&status=success&session_id={CHECKOUT_SESSION_ID}`,
        cancel_url: `${returnUrl}&status=cancelled`,
      });
      const destination = new URL(session.checkout_url);
      if (destination.protocol !== "https:") {
        throw new Error("Le lien de paiement est indisponible.");
      }
      return destination.href;
    },
    onSuccess: (url) => window.location.assign(url),
  });

  if (query.isPending) {
    return (
      <Skeleton className="h-48" aria-label="Chargement du Pack Urgence IA" />
    );
  }
  if (query.isError) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Pack Urgence IA indisponible</AlertTitle>
        <AlertDescription>
          <Button
            variant="outline"
            className="mt-2 min-h-11"
            onClick={() => void query.refetch()}
          >
            Réessayer
          </Button>
        </AlertDescription>
      </Alert>
    );
  }

  const pack = query.data;
  const priceId = pack.price_id;
  const priceLabel = formatPriceCents(pack.amount_cents, pack.currency);
  const showBalance =
    pack.oral_seconds_remaining > 0 || pack.writing_corrections_remaining > 0;

  return (
    <Card className="border-primary/25">
      <CardHeader>
        <div className="flex flex-wrap items-center gap-2">
          <span className="icon-box icon-box-accent">
            <Zap className="size-4" aria-hidden="true" />
          </span>
          <CardTitle as="h2">Pack Urgence IA</CardTitle>
          <Badge variant="secondary">Paiement unique</Badge>
        </div>
        <CardDescription>
          Ajoutez du temps et des corrections à votre formule actuelle. Le pack
          est disponible dès la confirmation du paiement.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <dl className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-xl border bg-muted/25 p-3">
            <dt className="text-sm text-muted-foreground">
              Conversation IA en direct
            </dt>
            <dd className="font-semibold tabular-nums">
              +{formatOralTime(pack.oral_seconds_added)}
            </dd>
          </div>
          <div className="rounded-xl border bg-muted/25 p-3">
            <dt className="text-sm text-muted-foreground">
              Corrections écrites IA
            </dt>
            <dd className="font-semibold tabular-nums">
              +{pack.writing_corrections_added} corrections
            </dd>
            <dd className="text-xs text-muted-foreground">
              Sections A et B avec reformulations
            </dd>
          </div>
        </dl>
        <p className="text-sm text-muted-foreground">
          Vos quotas inclus sont utilisés en premier. Le solde du pack reste
          disponible tant que votre abonnement est actif et se réactive avec
          votre prochain abonnement admissible.
        </p>
        {showBalance && (
          <div className="space-y-1 rounded-xl border p-3 text-sm">
            <p className="font-semibold">
              {pack.subscription_active
                ? "Solde du pack"
                : "Solde du pack en pause"}
            </p>
            <p className="tabular-nums">
              {formatOralTime(pack.oral_seconds_remaining)} de conversation ·{" "}
              {pack.writing_corrections_remaining} corrections{" "}
              {pack.subscription_active ? "disponibles" : "conservées"} dans le
              pack
            </p>
          </div>
        )}
        {purchase.isError && (
          <Alert variant="destructive">
            <AlertTitle>Paiement indisponible</AlertTitle>
            <AlertDescription>{purchase.error.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
      <CardFooter className="flex flex-wrap gap-3">
        <p className="text-xl font-bold tabular-nums">{priceLabel}</p>
        {pack.available_for_purchase && priceId ? (
          <Button
            className="min-h-11"
            disabled={purchase.isPending}
            onClick={() => purchase.mutate(priceId)}
          >
            {purchase.isPending ? "Ouverture du paiement…" : "Acheter le pack"}
          </Button>
        ) : !pack.subscription_active ? (
          <Button asChild variant="outline" className="min-h-11">
            <Link to="/pricing">Choisir un abonnement</Link>
          </Button>
        ) : (
          <Badge variant="secondary">Achat indisponible</Badge>
        )}
        {!pack.subscription_active && (
          <p className="basis-full text-sm text-muted-foreground">
            Pour les abonnements Essentiel, Intensif et VIP Examen actifs.
          </p>
        )}
      </CardFooter>
    </Card>
  );
}
