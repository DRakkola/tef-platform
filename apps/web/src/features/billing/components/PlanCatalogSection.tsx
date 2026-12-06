import { Link } from "react-router-dom";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import type { LearningPackage } from "@/features/learning/useLearningPackages";
import { formatPriceCents } from "../formatPrice";
import { hasPaidSubscription } from "./CurrentPlanHero";
import type { Subscription } from "../types";

export function PlanCatalogSection({
  offers,
  currentSubscription,
  onSelectPrice,
}: {
  offers: LearningPackage[];
  currentSubscription?: Subscription;
  onSelectPrice: (priceId: string) => void;
}) {
  const paid = hasPaidSubscription(currentSubscription);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-h3">Offres mensuelles</h2>
        <Button asChild variant="outline" className="min-h-11">
          <Link to="/pricing">Détail des formules</Link>
        </Button>
      </div>
      {paid && (
        <p className="text-sm text-muted-foreground">
          Vous pouvez comparer les offres et en choisir une nouvelle lorsque
          votre abonnement actuel se termine.
        </p>
      )}
      {offers.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          Aucune offre disponible pour le moment.
        </p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {offers.map((offer) => {
            const current =
              paid && currentSubscription?.product_sku === offer.sku;
            const priceId = offer.checkout_price_id;

            return (
              <Card key={offer.sku} className="flex flex-col">
                <CardHeader>
                  <CardTitle as="h3">{offer.name}</CardTitle>
                  <CardDescription>
                    {offer.tnd_monthly} DT / mois · paiement à venir
                  </CardDescription>
                </CardHeader>
                <CardContent className="grow">
                  <p className="text-xl font-bold tabular-nums">
                    {formatPriceCents(offer.eur_cents, "EUR")}{" "}
                    <span className="text-sm font-normal text-muted-foreground">
                      / mois
                    </span>
                  </p>
                </CardContent>
                {current && (
                  <CardFooter>
                    <Badge variant="secondary">Votre abonnement actuel</Badge>
                  </CardFooter>
                )}
                {currentSubscription && !paid && (
                  <CardFooter>
                    {priceId ? (
                      <Button
                        className="min-h-11 h-auto whitespace-normal py-2.5"
                        onClick={() => onSelectPrice(priceId)}
                      >
                        Choisir l’offre {offer.name}
                      </Button>
                    ) : (
                      <Badge variant="secondary">
                        Disponible prochainement
                      </Badge>
                    )}
                  </CardFooter>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
