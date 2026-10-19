import React from "react";
import { Badge } from "@/components/ui/badge";

interface ExerciseStatusBadgeProps {
  status?: string;
  is_published?: boolean;
  className?: string;
}

export const ExerciseStatusBadge: React.FC<ExerciseStatusBadgeProps> = ({
  status,
  is_published,
  className = "",
}) => {
  const effectiveStatus = is_published ? "published" : (status || "draft");

  switch (effectiveStatus) {
    case "published":
      return (
        <Badge
          variant="outline"
          className={`bg-emerald-50 text-emerald-700 border-emerald-300 dark:bg-emerald-950/40 dark:text-emerald-400 dark:border-emerald-800 ${className}`}
        >
          Publié
        </Badge>
      );
    case "archived":
      return (
        <Badge
          variant="outline"
          className={`bg-slate-100 text-slate-600 border-slate-300 dark:bg-slate-800/40 dark:text-slate-400 dark:border-slate-700 ${className}`}
        >
          Archivé
        </Badge>
      );
    case "draft":
    default:
      return (
        <Badge
          variant="outline"
          className={`bg-amber-50 text-amber-700 border-amber-300 dark:bg-amber-950/40 dark:text-amber-400 dark:border-amber-800 ${className}`}
        >
          Brouillon
        </Badge>
      );
  }
};
