import { AlertTriangle, LogOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";

export interface LeaveSpeakingDialogProps {
  returnFocus?: React.RefObject<HTMLButtonElement | null>;
  isOpen: boolean;
  onClose: () => void;
  onConfirmLeave: () => void;
  isTeacherSession?: boolean;
}

export function LeaveSpeakingDialog({
  isOpen,
  returnFocus,
  onClose,
  onConfirmLeave,
  isTeacherSession = false,
}: LeaveSpeakingDialogProps) {
  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        onCloseAutoFocus={(event) => {
          if (returnFocus?.current) {
            event.preventDefault();
            returnFocus.current.focus();
          }
        }}
        className="max-h-[90dvh] w-[calc(100%-2rem)] max-w-md overflow-y-auto rounded-2xl sm:rounded-2xl"
      >
        <DialogHeader className="space-y-2">
          <div className="size-10 rounded-full bg-warning/10 text-warning flex items-center justify-center">
            <AlertTriangle className="size-5" />
          </div>
          <DialogTitle className="text-base sm:text-lg">
            Quitter la session d'expression orale ?
          </DialogTitle>
          <DialogDescription className="text-xs sm:text-sm text-muted-foreground leading-relaxed">
            {isTeacherSession ? (
              <>
                Votre professeur est actuellement connecté. Si vous quittez la
                séance maintenant, le temps officiel de la réservation
                continuera de s'écouler sur le serveur.
              </>
            ) : (
              <>
                Le temps continue de s’écouler après votre départ. Si vous
                quittez maintenant, votre session pourra être marquée comme
                incomplète ou expirée.
              </>
            )}
          </DialogDescription>
        </DialogHeader>

        <DialogFooter className="flex flex-col-reverse sm:flex-row gap-2 pt-3">
          <Button
            variant="outline"
            onClick={onClose}
            className="min-h-11 w-full sm:w-auto cursor-pointer"
          >
            Poursuivre la session
          </Button>
          <Button
            variant="destructive"
            onClick={onConfirmLeave}
            className="min-h-11 w-full sm:w-auto cursor-pointer gap-1.5"
          >
            <LogOut className="size-4" />
            <span>Quitter la session</span>
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
