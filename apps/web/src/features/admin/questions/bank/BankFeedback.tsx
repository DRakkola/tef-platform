import { ApiError } from "@/core/api";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

function errorMessage(error: unknown) {
  return error instanceof ApiError &&
    error.status === 409 &&
    error.code === "CONCURRENT_MODIFICATION_CONFLICT"
    ? "Une autre modification a été enregistrée. Rechargez la version actuelle avant de réessayer."
    : error instanceof Error
      ? error.message
      : "Impossible de terminer cette action.";
}
export function BankError({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  return (
    <Alert variant="destructive">
      <AlertTitle>Action interrompue</AlertTitle>
      <AlertDescription>
        {errorMessage(error)}
        {onRetry && (
          <Button
            type="button"
            variant="outline"
            className="mt-3 min-h-11"
            onClick={onRetry}
          >
            Recharger
          </Button>
        )}
      </AlertDescription>
    </Alert>
  );
}
export function BankPagination({
  page,
  total,
  pageSize = 15,
  onChange,
}: {
  page: number;
  total: number;
  pageSize?: number;
  onChange: (n: number) => void;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <span className="text-sm text-muted-foreground">
        Page {page} sur {Math.max(1, Math.ceil(total / pageSize))} · {total}{" "}
        résultat(s)
      </span>
      <div className="flex gap-2">
        <Button
          variant="outline"
          className="min-h-11"
          disabled={page === 1}
          onClick={() => onChange(page - 1)}
        >
          Précédent
        </Button>
        <Button
          variant="outline"
          className="min-h-11"
          disabled={page * pageSize >= total}
          onClick={() => onChange(page + 1)}
        >
          Suivant
        </Button>
      </div>
    </div>
  );
}
