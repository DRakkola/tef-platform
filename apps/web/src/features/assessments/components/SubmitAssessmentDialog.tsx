import { Button } from "@/components/ui/button";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
} from "@/components/ui/sheet";

export interface SubmitAssessmentDialogProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: () => void;
  isSubmitting: boolean;
  answeredCount: number;
  totalQuestions: number;
  error?: string | null;
}
export const SubmitAssessmentDialog = ({
  isOpen,
  onClose,
  onConfirm,
  isSubmitting,
  answeredCount,
  totalQuestions,
  error,
}: SubmitAssessmentDialogProps) => {
  const unansweredCount = Math.max(0, totalQuestions - answeredCount);
  return (
    <Sheet
      open={isOpen}
      onOpenChange={(value) => {
        if (!value && !isSubmitting) onClose();
      }}
    >
      <SheetContent side="bottom" className="mx-auto max-w-xl rounded-t-2xl">
        <SheetHeader>
          <SheetTitle>Confirmer la soumission finale ?</SheetTitle>
          <SheetDescription>
            Vous avez répondu à {answeredCount} sur {totalQuestions} questions.
          </SheetDescription>
        </SheetHeader>
        <div className="space-y-4 px-4">
          {unansweredCount > 0 && (
            <Alert>
              <AlertTitle>
                {unansweredCount} question{unansweredCount > 1 ? "s" : ""} sans
                réponse.
              </AlertTitle>
              <AlertDescription>
                Vous pouvez soumettre dès maintenant ou reprendre l’épreuve pour
                compléter vos réponses.
              </AlertDescription>
            </Alert>
          )}
          <p className="text-sm text-muted-foreground">
            Vos réponses seront enregistrées avant la soumission. Une fois votre
            copie soumise, vous ne pourrez plus la modifier. Le résultat est une
            estimation d’entraînement.
          </p>
          {error && (
            <Alert variant="destructive">
              <AlertTitle>Soumission non confirmée</AlertTitle>
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}
        </div>
        <SheetFooter>
          <Button
            className="min-h-11"
            onClick={onConfirm}
            disabled={isSubmitting}
          >
            {isSubmitting
              ? "Enregistrement et soumission…"
              : "Confirmer et soumettre"}
          </Button>
          <Button
            variant="outline"
            className="min-h-11"
            onClick={onClose}
            disabled={isSubmitting}
          >
            Reprendre l’épreuve
          </Button>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  );
};
