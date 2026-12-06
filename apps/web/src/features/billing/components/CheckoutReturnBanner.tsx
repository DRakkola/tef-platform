import { CheckCircle2, Clock, CircleAlert, X } from "lucide-react";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

const messages = {
  success: {
    title: "Paiement confirmé avec succès !",
    detail: "Votre espace de facturation a été actualisé.",
    variant: "success",
    icon: CheckCircle2,
  },
  pending: {
    title: "Paiement en cours de confirmation",
    detail:
      "La commande sera mise à jour après confirmation du prestataire de paiement.",
    variant: "info",
    icon: Clock,
  },
  failed: {
    title: "Confirmation du paiement indisponible",
    detail: "Consultez votre historique avant de réessayer le paiement.",
    variant: "destructive",
    icon: CircleAlert,
  },
  cancelled: {
    title: "Paiement interrompu",
    detail:
      "Vous pouvez reprendre depuis les offres ou les recharges disponibles.",
    variant: "default",
    icon: CircleAlert,
  },
} as const;

export type CheckoutReturnStatus = keyof typeof messages | null;

export function CheckoutReturnBanner({
  status,
  onDismiss,
}: {
  status: CheckoutReturnStatus;
  onDismiss: () => void;
}) {
  if (!status) return null;
  const { title, detail, variant, icon: Icon } = messages[status];
  return (
    <Alert
      variant={variant}
      role={status === "failed" ? "alert" : "status"}
      className="pr-14"
    >
      <Icon aria-hidden="true" />
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>{detail}</AlertDescription>
      <Button
        type="button"
        variant="ghost"
        size="icon"
        className="absolute right-1 top-1 size-11"
        onClick={onDismiss}
        aria-label="Fermer la notification"
      >
        <X aria-hidden="true" />
      </Button>
    </Alert>
  );
}
