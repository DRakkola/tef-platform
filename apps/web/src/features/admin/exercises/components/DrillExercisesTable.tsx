import React from "react";
import { Link } from "react-router-dom";
import { Archive, CheckCircle, Edit, Eye, GitFork, MoreHorizontal } from "lucide-react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Checkbox } from "@/components/ui/checkbox";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { ExerciseItem } from "../../types";

const STATUS_STYLES: Record<string, string> = {
  published: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/20",
  archived: "bg-slate-500/10 text-slate-700 dark:text-slate-300 border-slate-500/20",
  draft: "bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/20",
};

interface DrillExercisesTableProps {
  exercises: ExerciseItem[];
  selectedIds: Set<string>;
  isBusy: boolean;
  onSelectAll: () => void;
  onToggleSelect: (id: string) => void;
  onPublish: (id: string, title: string) => void;
  onFork: (id: string, title: string) => void;
  onArchive: (id: string, title: string) => void;
}

export const DrillExercisesTable: React.FC<DrillExercisesTableProps> = ({
  exercises,
  selectedIds,
  isBusy,
  onSelectAll,
  onToggleSelect,
  onPublish,
  onFork,
  onArchive,
}) => {
  const allSelected = selectedIds.size === exercises.length && exercises.length > 0;

  return (
    <div className="rounded-2xl border border-border bg-card overflow-hidden shadow-xs">
      <Table className="text-xs">
        <TableHeader className="bg-muted/50 border-b border-border select-none">
          <TableRow className="hover:bg-transparent">
            <TableHead className="p-3 w-10 text-center">
              <div className="flex items-center justify-center">
                <Checkbox checked={allSelected} onCheckedChange={onSelectAll} aria-label="Sélectionner tout" />
              </div>
            </TableHead>
            <TableHead className="p-3 min-w-[260px] text-2xs font-semibold text-muted-foreground uppercase tracking-wider">
              Exercice
            </TableHead>
            <TableHead className="p-3 text-2xs font-semibold text-muted-foreground uppercase tracking-wider">
              Domaine
            </TableHead>
            <TableHead className="p-3 text-2xs font-semibold text-muted-foreground uppercase tracking-wider">
              Niveau
            </TableHead>
            <TableHead className="p-3 text-2xs font-semibold text-muted-foreground uppercase tracking-wider">
              Compétences
            </TableHead>
            <TableHead className="p-3 text-2xs font-semibold text-muted-foreground uppercase tracking-wider">
              Statut
            </TableHead>
            <TableHead className="p-3 text-right text-2xs font-semibold text-muted-foreground uppercase tracking-wider">
              Actions
            </TableHead>
          </TableRow>
        </TableHeader>

        <TableBody className="divide-y divide-border/60">
          {exercises.map((ex) => {
            const isSelected = selectedIds.has(ex.id);
            return (
              <TableRow
                key={ex.id}
                data-state={isSelected ? "selected" : undefined}
                className={`hover:bg-muted/30 transition ${isSelected ? "bg-primary/5" : ""}`}
              >
                <TableCell className="p-3 text-center">
                  <div className="flex items-center justify-center">
                    <Checkbox
                      checked={isSelected}
                      onCheckedChange={() => onToggleSelect(ex.id)}
                      disabled={isBusy}
                      aria-label={`Sélectionner « ${ex.title} »`}
                    />
                  </div>
                </TableCell>

                <TableCell className="p-3">
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-foreground leading-tight">{ex.title}</span>
                      <span className="shrink-0 px-1.5 py-0.5 rounded bg-muted text-primary font-mono font-bold text-[10px] border border-border">
                        v{ex.version}
                      </span>
                    </div>
                    <p className="text-2xs text-muted-foreground line-clamp-1">{ex.prompt}</p>
                  </div>
                </TableCell>

                <TableCell className="p-3">
                  <span className="px-2 py-0.5 rounded bg-muted text-primary uppercase font-medium whitespace-nowrap">
                    {ex.domain || ex.category}
                  </span>
                </TableCell>

                <TableCell className="p-3">
                  <span className="px-2 py-0.5 rounded bg-muted text-foreground font-mono whitespace-nowrap">
                    {ex.level}
                  </span>
                </TableCell>

                <TableCell className="p-3">
                  {ex.skills && ex.skills.length > 0 ? (
                    <div className="flex flex-wrap items-center gap-1">
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-primary/10 text-primary border border-primary/20 font-medium">
                        {ex.skills[0].skill_name || ex.skills[0].skill_code || ex.skills[0].skill_id}
                      </span>
                      {ex.skills.length > 1 && (
                        <span className="text-[10px] text-muted-foreground font-medium">
                          +{ex.skills.length - 1}
                        </span>
                      )}
                    </div>
                  ) : (
                    <span className="text-muted-foreground">—</span>
                  )}
                </TableCell>

                <TableCell className="p-3">
                  <span
                    className={`inline-block px-2 py-0.5 rounded border uppercase font-bold text-[10px] whitespace-nowrap ${
                      STATUS_STYLES[ex.status] || STATUS_STYLES.draft
                    }`}
                  >
                    {ex.status}
                  </span>
                </TableCell>

                <TableCell className="p-3">
                  <div className="flex items-center justify-end gap-1.5">
                    <Button
                      asChild
                      size="sm"
                      variant="outline"
                      className="h-8 text-xs border-border text-foreground hover:bg-muted gap-1"
                    >
                      <Link to={`/admin/exercises/${ex.id}`}>
                        <Eye className="h-3.5 w-3.5 text-blue-500" /> Détails
                      </Link>
                    </Button>
                    <Button
                      asChild
                      size="sm"
                      variant="outline"
                      className="h-8 w-8 p-0 border-border text-foreground hover:bg-muted"
                      title="Modifier"
                    >
                      <Link to={`/admin/exercises/${ex.id}/edit`}>
                        <Edit className="h-3.5 w-3.5 text-amber-500" />
                      </Link>
                    </Button>

                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button
                          size="sm"
                          variant="ghost"
                          className="h-8 w-8 p-0 text-muted-foreground hover:text-foreground"
                          title="Plus d'actions"
                        >
                          <MoreHorizontal className="h-4 w-4" />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end" className="text-xs">
                        {ex.status !== "published" && ex.status !== "archived" && (
                          <DropdownMenuItem
                            disabled={isBusy}
                            onClick={() => onPublish(ex.id, ex.title)}
                            className="gap-2 cursor-pointer"
                          >
                            <CheckCircle className="h-3.5 w-3.5 text-emerald-600" /> Publier
                          </DropdownMenuItem>
                        )}
                        <DropdownMenuItem
                          disabled={isBusy}
                          onClick={() => onFork(ex.id, ex.title)}
                          className="gap-2 cursor-pointer"
                        >
                          <GitFork className="h-3.5 w-3.5 text-purple-500" /> Fork (nouvelle version)
                        </DropdownMenuItem>
                        {ex.status !== "archived" && (
                          <>
                            <DropdownMenuSeparator />
                            <DropdownMenuItem
                              disabled={isBusy}
                              onClick={() => onArchive(ex.id, ex.title)}
                              className="gap-2 cursor-pointer text-destructive focus:text-destructive"
                            >
                              <Archive className="h-3.5 w-3.5" /> Archiver
                            </DropdownMenuItem>
                          </>
                        )}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </div>
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
};
