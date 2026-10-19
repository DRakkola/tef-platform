import React from "react";
import { Archive, CheckCircle2, GitFork, Loader2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";

interface BulkActionsDockProps {
  count: number;
  publishEligible: number;
  archiveEligible: number;
  forkEligible: number;
  isBusy: boolean;
  onPublish: () => void;
  onArchive: () => void;
  onFork: () => void;
  onClear: () => void;
}

export const BulkActionsDock: React.FC<BulkActionsDockProps> = ({
  count,
  publishEligible,
  archiveEligible,
  forkEligible,
  isBusy,
  onPublish,
  onArchive,
  onFork,
  onClear,
}) => {
  if (count === 0) return null;

  return (
    <div className="fixed bottom-4 left-1/2 -translate-x-1/2 z-40 bg-card/95 backdrop-blur-md border border-border/80 rounded-2xl shadow-2xl px-3 py-2 flex items-center gap-2 text-xs animate-in fade-in slide-in-from-bottom-3 duration-200">
      <span className="font-semibold text-foreground px-1.5 flex items-center gap-1.5 whitespace-nowrap">
        {isBusy ? (
          <Loader2 className="h-4 w-4 text-primary animate-spin" />
        ) : (
          <CheckCircle2 className="h-4 w-4 text-primary" />
        )}
        {count} sélectionné{count > 1 ? "s" : ""}
      </span>

      <Separator orientation="vertical" className="h-4" />

      <Button
        size="sm"
        variant="outline"
        onClick={onPublish}
        disabled={isBusy || publishEligible === 0}
        className="h-8 text-xs gap-1.5 text-emerald-600 dark:text-emerald-400 border-border hover:bg-emerald-500/10"
        title={publishEligible === 0 ? "Aucun brouillon sélectionné à publier" : undefined}
      >
        <CheckCircle2 className="h-3.5 w-3.5" /> Publier
        {publishEligible > 0 && publishEligible !== count && (
          <span className="text-[10px] text-muted-foreground font-mono">({publishEligible})</span>
        )}
      </Button>

      <Button
        size="sm"
        variant="outline"
        onClick={onArchive}
        disabled={isBusy || archiveEligible === 0}
        className="h-8 text-xs gap-1.5 text-zinc-600 dark:text-zinc-400 border-border hover:bg-muted"
        title={archiveEligible === 0 ? "Aucun exercice non archivé sélectionné" : undefined}
      >
        <Archive className="h-3.5 w-3.5" /> Archiver
        {archiveEligible > 0 && archiveEligible !== count && (
          <span className="text-[10px] text-muted-foreground font-mono">({archiveEligible})</span>
        )}
      </Button>

      <Button
        size="sm"
        variant="outline"
        onClick={onFork}
        disabled={isBusy || forkEligible === 0}
        className="h-8 text-xs gap-1.5 text-purple-600 dark:text-purple-400 border-border hover:bg-purple-500/10"
      >
        <GitFork className="h-3.5 w-3.5" /> Fork
        {forkEligible > 0 && forkEligible !== count && (
          <span className="text-[10px] text-muted-foreground font-mono">({forkEligible})</span>
        )}
      </Button>

      <Separator orientation="vertical" className="h-4" />

      <Button
        size="sm"
        variant="ghost"
        onClick={onClear}
        disabled={isBusy}
        className="h-8 text-xs text-muted-foreground hover:text-foreground gap-1"
      >
        <X className="h-3.5 w-3.5" /> Désélectionner
      </Button>
    </div>
  );
};
