import React, { useEffect, useState, useMemo } from "react";
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Card } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  Search,
  Eye,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  FileCheck2,
  Loader2,
  Tag,
  Copy,
  Layers,
  Trash2,
} from "lucide-react";
import {
  fetchAllExerciseImportRows,
  fetchExerciseImportJobs,
  commitArbitraryExerciseImportRows,
  reviewRowTaxonomy,
  resolveRowDuplicate,
  fetchSkills,
  deleteExerciseImportRow,
  deleteExerciseImportRowsBatch,
} from "../../api";
import type {
  ExerciseImportRowItem,
  ExerciseImportJobItem,
  SkillItem,
} from "../../types";

interface UnifiedStagedQuestionsTableProps {
  initialJobId?: string;
  onRefreshParent?: () => void;
  showHeader?: boolean;
}

export const UnifiedStagedQuestionsTable: React.FC<UnifiedStagedQuestionsTableProps> = ({
  initialJobId,
  onRefreshParent,
  showHeader = true,
}) => {
  const [rows, setRows] = useState<ExerciseImportRowItem[]>([]);
  const [jobs, setJobs] = useState<ExerciseImportJobItem[]>([]);
  const [skills, setSkills] = useState<SkillItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState<{ type: "success" | "error" | "info"; text: string } | null>(null);

  // Filters
  const [selectedJobId, setSelectedJobId] = useState<string>(initialJobId || "all");
  const [searchQuery, setSearchQuery] = useState("");
  const [validationFilter, setValidationFilter] = useState<string>("all");
  const [duplicateFilter, setDuplicateFilter] = useState<string>("all");
  const [commitFilter, setCommitFilter] = useState<string>("all");
  const [domainFilter, setDomainFilter] = useState<string>("all");

  // Selection
  const [selectedRowIds, setSelectedRowIds] = useState<Set<string>>(new Set());

  // Modals & Drawers
  const [previewRow, setPreviewRow] = useState<ExerciseImportRowItem | null>(null);
  const [previewModalOpen, setPreviewModalOpen] = useState(false);

  const [taxonomyRow, setTaxonomyRow] = useState<ExerciseImportRowItem | null>(null);
  const [taxonomyModalOpen, setTaxonomyModalOpen] = useState(false);
  const [overrideSkillId, setOverrideSkillId] = useState("");
  const [overrideSubskillId, setOverrideSubskillId] = useState("");
  const [isUpdatingTaxonomy, setIsUpdatingTaxonomy] = useState(false);

  const [duplicateRow, setDuplicateRow] = useState<ExerciseImportRowItem | null>(null);
  const [duplicateModalOpen, setDuplicateModalOpen] = useState(false);
  const [isResolvingDuplicate, setIsResolvingDuplicate] = useState(false);

  const [commitModalOpen, setCommitModalOpen] = useState(false);
  const [isCommitting, setIsCommitting] = useState(false);
  const [commitResult, setCommitResult] = useState<{
    total_processed: number;
    committed_count: number;
    skipped_count: number;
    failed_count: number;
    already_committed_count: number;
    outcomes: any[];
  } | null>(null);

  // Deletion States
  const [rowToDelete, setRowToDelete] = useState<ExerciseImportRowItem | null>(null);
  const [deleteSingleModalOpen, setDeleteSingleModalOpen] = useState(false);
  const [deleteBatchModalOpen, setDeleteBatchModalOpen] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  const loadData = async () => {
    setLoading(true);
    setMsg(null);
    try {
      const [rowsRes, jobsRes, skillsRes] = await Promise.all([
        fetchAllExerciseImportRows({ page: 1, pageSize: 500 }),
        fetchExerciseImportJobs(1, 100).catch(() => ({ items: [], total: 0 })),
        fetchSkills().catch(() => []),
      ]);

      setRows(rowsRes.items || []);
      setJobs(jobsRes.items || []);
      setSkills((skillsRes || []).filter((s: SkillItem) => s.is_active !== false));
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Erreur de chargement des questions en staging." });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  useEffect(() => {
    if (initialJobId) {
      setSelectedJobId(initialJobId);
    }
  }, [initialJobId]);

  // Derived filtered rows
  const filteredRows = useMemo(() => {
    return rows.filter((r) => {
      // Job filter
      if (selectedJobId !== "all" && r.job_id !== selectedJobId) {
        return false;
      }

      // Validation filter
      if (validationFilter === "valid" && r.validation_status !== "valid") return false;
      if (validationFilter === "invalid" && r.validation_status === "valid") return false;

      // Duplicate filter
      if (duplicateFilter === "unique" && r.duplicate_status && r.duplicate_status !== "unique") return false;
      if (duplicateFilter === "duplicates" && (!r.duplicate_status || r.duplicate_status === "unique")) return false;

      // Commit filter
      if (commitFilter === "committed" && r.commit_status !== "committed") return false;
      if (commitFilter === "uncommitted" && r.commit_status === "committed") return false;
      if (commitFilter === "ready" && (r.validation_status !== "valid" || r.commit_status === "committed")) return false;

      // Domain filter
      const p = r.normalized_payload || r.raw_payload || {};
      const rowDomain = (p.domain || p.category || "").toLowerCase();
      if (domainFilter !== "all" && rowDomain !== domainFilter) return false;

      // Search query
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const title = (p.title || "").toLowerCase();
        const prompt = (p.prompt || "").toLowerCase();
        const extId = (r.external_id || "").toLowerCase();
        const filename = (r.job_filename || "").toLowerCase();
        if (!title.includes(q) && !prompt.includes(q) && !extId.includes(q) && !filename.includes(q)) {
          return false;
        }
      }

      return true;
    });
  }, [rows, selectedJobId, validationFilter, duplicateFilter, commitFilter, domainFilter, searchQuery]);

  // Summary Metrics across all loaded rows
  const metrics = useMemo(() => {
    const total = rows.length;
    const valid = rows.filter((r) => r.validation_status === "valid").length;
    const errors = rows.filter((r) => r.validation_status !== "valid").length;
    const duplicates = rows.filter((r) => r.duplicate_status && r.duplicate_status !== "unique").length;
    const committed = rows.filter((r) => r.commit_status === "committed").length;
    const ready = rows.filter((r) => r.validation_status === "valid" && r.commit_status !== "committed").length;
    return { total, valid, errors, duplicates, committed, ready };
  }, [rows]);

  // Selection handlers
  const handleToggleSelectRow = (id: string) => {
    setSelectedRowIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleSelectAllVisible = () => {
    if (selectedRowIds.size === filteredRows.length && filteredRows.length > 0) {
      setSelectedRowIds(new Set());
    } else {
      setSelectedRowIds(new Set(filteredRows.map((r) => r.id)));
    }
  };

  // Preview Modal
  const handleOpenPreview = (row: ExerciseImportRowItem) => {
    setPreviewRow(row);
    setPreviewModalOpen(true);
  };

  // Taxonomy Modal
  const handleOpenTaxonomy = (row: ExerciseImportRowItem) => {
    setTaxonomyRow(row);
    setOverrideSkillId(row.resolved_skill_id || row.taxonomy_suggested_skill_id || "");
    setOverrideSubskillId(row.resolved_subskill_id || row.taxonomy_suggested_subskill_id || "");
    setTaxonomyModalOpen(true);
  };

  const handleSaveTaxonomy = async (action: "accept" | "override" | "reject") => {
    if (!taxonomyRow) return;
    setIsUpdatingTaxonomy(true);
    try {
      const updated = await reviewRowTaxonomy(taxonomyRow.id, {
        action,
        skill_id: action === "override" ? overrideSkillId : undefined,
        subskill_id: action === "override" ? (overrideSubskillId || undefined) : undefined,
      });
      setRows((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      setMsg({ type: "success", text: `Taxonomie mise à jour (${action}) pour la question #${taxonomyRow.row_number}.` });
      setTaxonomyModalOpen(false);
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de mise à jour de la taxonomie." });
    } finally {
      setIsUpdatingTaxonomy(false);
    }
  };

  // Duplicate Resolution Modal
  const handleOpenDuplicate = (row: ExerciseImportRowItem) => {
    setDuplicateRow(row);
    setDuplicateModalOpen(true);
  };

  const handleSaveDuplicateResolution = async (resolution: "keep_as_new" | "skip") => {
    if (!duplicateRow) return;
    setIsResolvingDuplicate(true);
    try {
      const updated = await resolveRowDuplicate(duplicateRow.id, { resolution });
      setRows((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      setMsg({
        type: "success",
        text: `Doublon résolu (${resolution}) pour la question #${duplicateRow.row_number}.`,
      });
      setDuplicateModalOpen(false);
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de résolution du doublon." });
    } finally {
      setIsResolvingDuplicate(false);
    }
  };

  // Batch Commit
  const handleOpenCommitModal = () => {
    setCommitResult(null);
    setCommitModalOpen(true);
  };

  const handleExecuteCommit = async () => {
    // Determine which row IDs to commit: selected rows, or all ready rows if none selected
    const targetIds = selectedRowIds.size > 0
      ? Array.from(selectedRowIds)
      : filteredRows.filter((r) => r.validation_status === "valid" && r.commit_status !== "committed").map((r) => r.id);

    if (targetIds.length === 0) {
      setMsg({ type: "info", text: "Aucune question éligible sélectionnée pour le commit." });
      setCommitModalOpen(false);
      return;
    }

    setIsCommitting(true);
    try {
      const result = await commitArbitraryExerciseImportRows(targetIds);
      setCommitResult(result);
      setMsg({
        type: "success",
        text: `${result.committed_count} question(s) importée(s) avec succès dans la bibliothèque d'exercices.`,
      });
      setSelectedRowIds(new Set());
      await loadData();
      if (onRefreshParent) onRefreshParent();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Erreur lors du commit des questions." });
    } finally {
      setIsCommitting(false);
    }
  };

  // Single Row Deletion
  const handleOpenDeleteSingle = (row: ExerciseImportRowItem) => {
    setRowToDelete(row);
    setDeleteSingleModalOpen(true);
  };

  const handleConfirmDeleteSingle = async () => {
    if (!rowToDelete) return;
    setIsDeleting(true);
    try {
      const res = await deleteExerciseImportRow(rowToDelete.id);
      setRows((prev) => prev.filter((r) => r.id !== rowToDelete.id));
      setSelectedRowIds((prev) => {
        const next = new Set(prev);
        next.delete(rowToDelete.id);
        return next;
      });
      const extraNotice = res.parent_job_deleted
        ? " Le lot parent vide a été automatiquement purgé."
        : "";
      setMsg({
        type: "success",
        text: `Question #${rowToDelete.row_number} supprimée du staging avec succès.${extraNotice}`,
      });
      setDeleteSingleModalOpen(false);
      setRowToDelete(null);
      if (res.parent_job_deleted) {
        setJobs((prev) => prev.filter((j) => j.id !== rowToDelete.job_id));
      }
      if (onRefreshParent) onRefreshParent();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de la suppression de la question." });
    } finally {
      setIsDeleting(false);
    }
  };

  // Batch Row Deletion
  const handleOpenDeleteBatch = () => {
    if (selectedRowIds.size === 0) return;
    setDeleteBatchModalOpen(true);
  };

  const handleConfirmDeleteBatch = async () => {
    if (selectedRowIds.size === 0) return;
    setIsDeleting(true);
    const idsToDelete = Array.from(selectedRowIds);
    try {
      const res = await deleteExerciseImportRowsBatch(idsToDelete);
      const deletedSet = new Set(res.deleted_row_ids);
      setRows((prev) => prev.filter((r) => !deletedSet.has(r.id)));
      setSelectedRowIds(new Set());
      if (res.auto_deleted_jobs && res.auto_deleted_jobs.length > 0) {
        const purgedJobsSet = new Set(res.auto_deleted_jobs);
        setJobs((prev) => prev.filter((j) => !purgedJobsSet.has(j.id)));
      }
      const extraJobsNotice =
        res.auto_deleted_jobs && res.auto_deleted_jobs.length > 0
          ? ` (${res.auto_deleted_jobs.length} lot(s) vide(s) purgé(s))`
          : "";
      setMsg({
        type: "success",
        text: `${res.deleted_count} question(s) supprimée(s) du staging avec succès.${extraJobsNotice}`,
      });
      setDeleteBatchModalOpen(false);
      if (onRefreshParent) onRefreshParent();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de la suppression par lot." });
    } finally {
      setIsDeleting(false);
    }
  };

  // Get job filename helper
  const getJobLabel = (row: ExerciseImportRowItem) => {
    if (row.job_filename) return row.job_filename;
    const parentJob = jobs.find((j) => j.id === row.job_id);
    if (parentJob) return parentJob.filename || parentJob.file_name || `Lot ${parentJob.id.slice(0, 8)}`;
    return `Lot ${row.job_id.slice(0, 8)}`;
  };

  return (
    <div className="space-y-4">
      {/* Notifications */}
      {msg && (
        <div
          className={`p-3 rounded-md flex items-center justify-between text-xs border ${
            msg.type === "success"
              ? "bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/30 dark:text-emerald-300 dark:border-emerald-800"
              : msg.type === "error"
              ? "bg-destructive/10 text-destructive border-destructive/20"
              : "bg-blue-50 text-blue-800 border-blue-200"
          }`}
        >
          <div className="flex items-center gap-2">
            {msg.type === "success" ? (
              <CheckCircle2 className="w-4 h-4 shrink-0" />
            ) : (
              <AlertCircle className="w-4 h-4 shrink-0" />
            )}
            <span>{msg.text}</span>
          </div>
          <button
            onClick={() => setMsg(null)}
            className="text-muted-foreground hover:text-foreground text-xs ml-4"
          >
            ✕
          </button>
        </div>
      )}

      {/* Summary Metrics Bar */}
      {showHeader && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
          <Card className="p-3 bg-card border-border/70">
            <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">
              Total Staging
            </span>
            <div className="mt-1 font-semibold text-lg text-foreground">{metrics.total}</div>
          </Card>
          <Card className="p-3 bg-card border-border/70">
            <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">
              Valides
            </span>
            <div className="mt-1 font-semibold text-lg text-emerald-600 dark:text-emerald-400">
              {metrics.valid}
            </div>
          </Card>
          <Card className="p-3 bg-card border-border/70">
            <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">
              Erreurs Format
            </span>
            <div className="mt-1 font-semibold text-lg text-destructive">{metrics.errors}</div>
          </Card>
          <Card className="p-3 bg-card border-border/70">
            <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">
              Doublons
            </span>
            <div className="mt-1 font-semibold text-lg text-amber-600 dark:text-amber-400">
              {metrics.duplicates}
            </div>
          </Card>
          <Card className="p-3 bg-card border-border/70">
            <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">
              Prêtes au Commit
            </span>
            <div className="mt-1 font-semibold text-lg text-blue-600 dark:text-blue-400">
              {metrics.ready}
            </div>
          </Card>
          <Card className="p-3 bg-card border-border/70">
            <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">
              Commises
            </span>
            <div className="mt-1 font-semibold text-lg text-emerald-700 dark:text-emerald-300">
              {metrics.committed}
            </div>
          </Card>
        </div>
      )}

      {/* Global Toolbar & Filter Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 bg-card border border-border p-3 rounded-xl text-xs">
        <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[300px]">
          {/* Search Input */}
          <div className="relative min-w-[200px] flex-1 sm:flex-none">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-muted-foreground" />
            <Input
              type="text"
              placeholder="Rechercher par titre, énoncé..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-8 h-8 text-xs bg-muted/40"
            />
          </div>

          {/* Lot Filter Dropdown */}
          <select
            value={selectedJobId}
            onChange={(e) => setSelectedJobId(e.target.value)}
            className="h-8 rounded-md border border-input bg-background px-2.5 text-xs text-foreground font-medium"
            title="Filtrer par Lot d'import"
          >
            <option value="all">Tous les lots ({jobs.length})</option>
            {jobs.map((j) => (
              <option key={j.id} value={j.id}>
                {j.filename || j.file_name || `Lot ${j.id.slice(0, 8)}`} ({j.valid_rows} valides)
              </option>
            ))}
          </select>

          {/* Validation Status Filter */}
          <select
            value={validationFilter}
            onChange={(e) => setValidationFilter(e.target.value)}
            className="h-8 rounded-md border border-input bg-background px-2.5 text-xs text-foreground font-medium"
            title="Filtrer par statut de validation"
          >
            <option value="all">Validation: Toutes</option>
            <option value="valid">Valides uniquement</option>
            <option value="invalid">Erreurs uniquement</option>
          </select>

          {/* Duplicate Filter */}
          <select
            value={duplicateFilter}
            onChange={(e) => setDuplicateFilter(e.target.value)}
            className="h-8 rounded-md border border-input bg-background px-2.5 text-xs text-foreground font-medium"
            title="Filtrer par doublon"
          >
            <option value="all">Doublons: Tous</option>
            <option value="unique">Uniques uniquement</option>
            <option value="duplicates">Doublons détectés</option>
          </select>

          {/* Commit Status Filter */}
          <select
            value={commitFilter}
            onChange={(e) => setCommitFilter(e.target.value)}
            className="h-8 rounded-md border border-input bg-background px-2.5 text-xs text-foreground font-medium"
            title="Filtrer par état de commit"
          >
            <option value="all">Commit: Tous</option>
            <option value="ready">Prêtes au commit</option>
            <option value="uncommitted">Non commises</option>
            <option value="committed">Déjà commises</option>
          </select>

          {/* Domain Filter */}
          <select
            value={domainFilter}
            onChange={(e) => setDomainFilter(e.target.value)}
            className="h-8 rounded-md border border-input bg-background px-2.5 text-xs text-foreground font-medium"
            title="Filtrer par domaine"
          >
            <option value="all">Domaines: Tous</option>
            <option value="reading">Compréhension écrite (reading)</option>
            <option value="listening">Compréhension orale (listening)</option>
            <option value="writing">Expression écrite (writing)</option>
            <option value="speaking">Expression orale (speaking)</option>
            <option value="grammar">Grammaire</option>
            <option value="vocabulary">Vocabulaire</option>
            <option value="conjugation">Conjugaison</option>
          </select>
        </div>

        {/* Action Buttons */}
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={loadData}
            disabled={loading}
            className="h-8 text-xs gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Actualiser
          </Button>

          <Button
            size="sm"
            onClick={handleOpenCommitModal}
            disabled={loading || (selectedRowIds.size === 0 && metrics.ready === 0)}
            className="h-8 text-xs bg-emerald-600 hover:bg-emerald-700 text-white gap-1.5 font-semibold"
          >
            <FileCheck2 className="w-3.5 h-3.5" />
            {selectedRowIds.size > 0
              ? `Commettre la sélection (${selectedRowIds.size})`
              : `Commettre les prêtes (${metrics.ready})`}
          </Button>
        </div>
      </div>

      {/* Selected Items Action Bar */}
      {selectedRowIds.size > 0 && (
        <div className="flex items-center justify-between p-2.5 bg-primary/10 border border-primary/20 rounded-lg text-xs">
          <div className="flex items-center gap-2 font-medium text-foreground">
            <span className="font-semibold text-primary">{selectedRowIds.size}</span> question(s) sélectionnée(s)
            sur {filteredRows.length} affichée(s)
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setSelectedRowIds(new Set())}
              className="h-7 text-xs"
            >
              Désélectionner tout
            </Button>
            <Button
              variant="destructive"
              size="sm"
              onClick={handleOpenDeleteBatch}
              className="h-7 text-xs font-semibold gap-1.5"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Supprimer la sélection ({selectedRowIds.size})
            </Button>
            <Button
              size="sm"
              onClick={handleOpenCommitModal}
              className="h-7 text-xs bg-emerald-600 hover:bg-emerald-700 text-white font-semibold gap-1.5"
            >
              <FileCheck2 className="w-3.5 h-3.5" />
              Commettre la sélection ({selectedRowIds.size})
            </Button>
          </div>
        </div>
      )}

      {/* Shadcn UI Table of All Staged Lines */}
      <div className="rounded-xl border border-border bg-card overflow-hidden">
        {loading ? (
          <div className="py-16 text-center">
            <Loader2 className="w-7 h-7 animate-spin text-primary mx-auto mb-2" />
            <p className="text-xs text-muted-foreground font-medium">
              Chargement des questions en staging...
            </p>
          </div>
        ) : filteredRows.length === 0 ? (
          <div className="py-16 text-center text-muted-foreground space-y-2">
            <Layers className="w-8 h-8 mx-auto text-muted-foreground/60 mb-1" />
            <p className="text-sm font-semibold text-foreground">Aucune question trouvée</p>
            <p className="text-xs max-w-sm mx-auto">
              {rows.length === 0
                ? "Aucune question n'est actuellement en attente d'approbation dans le staging."
                : "Aucune question ne correspond aux filtres appliqués ci-dessus."}
            </p>
            {rows.length > 0 && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setSelectedJobId("all");
                  setValidationFilter("all");
                  setDuplicateFilter("all");
                  setCommitFilter("all");
                  setDomainFilter("all");
                  setSearchQuery("");
                }}
                className="mt-2 text-xs"
              >
                Réinitialiser les filtres
              </Button>
            )}
          </div>
        ) : (
          <Table>
            <TableHeader className="bg-muted/50 border-b border-border">
              <TableRow>
                <TableHead className="w-10 text-center">
                  <input
                    type="checkbox"
                    checked={
                      selectedRowIds.size === filteredRows.length && filteredRows.length > 0
                    }
                    onChange={handleSelectAllVisible}
                    className="rounded border-input text-primary focus:ring-primary h-3.5 w-3.5"
                    title="Tout sélectionner"
                  />
                </TableHead>
                <TableHead className="min-w-[140px] text-xs font-semibold">Lot d'origine</TableHead>
                <TableHead className="min-w-[240px] text-xs font-semibold">Titre & Énoncé</TableHead>
                <TableHead className="w-[120px] text-xs font-semibold">Domaine & Niveau</TableHead>
                <TableHead className="w-[100px] text-xs font-semibold">Validation</TableHead>
                <TableHead className="w-[110px] text-xs font-semibold">Taxonomie</TableHead>
                <TableHead className="w-[100px] text-xs font-semibold">Doublon</TableHead>
                <TableHead className="w-[100px] text-xs font-semibold">Statut</TableHead>
                <TableHead className="w-[100px] text-right text-xs font-semibold">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {filteredRows.map((row) => {
                const payload = row.normalized_payload || row.raw_payload || {};
                const isSelected = selectedRowIds.has(row.id);
                const isDup = row.duplicate_status && row.duplicate_status !== "unique";
                const domain = payload.domain || payload.category || "reading";

                return (
                  <TableRow
                    key={row.id}
                    data-state={isSelected ? "selected" : undefined}
                    className="hover:bg-muted/30 transition-colors text-xs"
                  >
                    {/* Checkbox */}
                    <TableCell className="text-center py-2.5">
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={() => handleToggleSelectRow(row.id)}
                        className="rounded border-input text-primary focus:ring-primary h-3.5 w-3.5"
                      />
                    </TableCell>

                    {/* Lot / Source */}
                    <TableCell className="py-2.5">
                      <div className="font-medium text-foreground truncate max-w-[160px]" title={getJobLabel(row)}>
                        {getJobLabel(row)}
                      </div>
                      <div className="text-[10px] text-muted-foreground font-mono">
                        Ligne #{row.row_number ?? row.row_index}
                      </div>
                    </TableCell>

                    {/* Titre & Énoncé */}
                    <TableCell className="py-2.5 max-w-sm">
                      <div className="font-semibold text-foreground truncate">
                        {payload.title || "Sans titre"}
                      </div>
                      <div className="text-muted-foreground truncate text-[11px] mt-0.5">
                        {payload.prompt || "Sans énoncé"}
                      </div>
                    </TableCell>

                    {/* Domaine & Niveau */}
                    <TableCell className="py-2.5">
                      <div className="flex items-center gap-1.5">
                        <Badge variant="outline" className="text-[10px] font-semibold px-1.5 py-0">
                          {payload.level || "B2"}
                        </Badge>
                        <span className="capitalize text-muted-foreground text-[11px] font-medium">
                          {domain}
                        </span>
                      </div>
                    </TableCell>

                    {/* Validation */}
                    <TableCell className="py-2.5">
                      {row.validation_status === "valid" ? (
                        <Badge
                          variant="outline"
                          className="bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20 text-[10px] font-semibold"
                        >
                          Valide
                        </Badge>
                      ) : (
                        <Badge variant="destructive" className="text-[10px] font-semibold">
                          Erreurs ({row.validation_errors?.length || 1})
                        </Badge>
                      )}
                    </TableCell>

                    {/* Taxonomie */}
                    <TableCell className="py-2.5">
                      {row.resolved_skill_id || row.taxonomy_suggested_skill_id ? (
                        <div className="space-y-0.5">
                          <Badge
                            variant={row.taxonomy_status === "human_approved" ? "default" : "secondary"}
                            className="text-[10px] font-medium"
                          >
                            {row.taxonomy_status === "human_approved" ? "Validée" : row.taxonomy_status || "Suggérée"}
                          </Badge>
                          {row.ai_confidence && (
                            <div className="text-[10px] text-muted-foreground">
                              {(row.ai_confidence * 100).toFixed(0)}% conf.
                            </div>
                          )}
                        </div>
                      ) : (
                        <span className="text-muted-foreground italic text-[11px]">Non assignée</span>
                      )}
                    </TableCell>

                    {/* Doublon */}
                    <TableCell className="py-2.5">
                      {isDup ? (
                        <Badge
                          variant="outline"
                          className="bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/30 text-[10px] font-semibold cursor-pointer"
                          onClick={() => handleOpenDuplicate(row)}
                        >
                          {row.duplicate_resolution ? `Résolu (${row.duplicate_resolution})` : "Doublon"}
                        </Badge>
                      ) : (
                        <Badge
                          variant="outline"
                          className="bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20 text-[10px]"
                        >
                          Unique
                        </Badge>
                      )}
                    </TableCell>

                    {/* Statut Commit */}
                    <TableCell className="py-2.5">
                      {row.commit_status === "committed" ? (
                        <Badge className="bg-emerald-600 text-white text-[10px] font-semibold">
                          Commis
                        </Badge>
                      ) : row.commit_status === "failed" ? (
                        <Badge variant="destructive" className="text-[10px]">
                          Échec
                        </Badge>
                      ) : row.validation_status === "valid" ? (
                        <Badge
                          variant="outline"
                          className="text-blue-600 border-blue-300 dark:text-blue-400 text-[10px] font-semibold"
                        >
                          Prête
                        </Badge>
                      ) : (
                        <Badge variant="secondary" className="text-[10px]">
                          En attente
                        </Badge>
                      )}
                    </TableCell>

                    {/* Actions */}
                    <TableCell className="py-2.5 text-right">
                      <div className="flex items-center justify-end gap-1">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleOpenPreview(row)}
                          className="h-7 px-2 text-[11px] gap-1"
                          aria-label={`Aperçu question #${row.row_number}`}
                        >
                          <Eye className="w-3 h-3" />
                          <span>Aperçu</span>
                        </Button>

                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => handleOpenTaxonomy(row)}
                          className="h-7 w-7 p-0"
                          title="Modifier la taxonomie"
                        >
                          <Tag className="w-3.5 h-3.5 text-muted-foreground" />
                        </Button>

                        {isDup && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => handleOpenDuplicate(row)}
                            className="h-7 w-7 p-0 text-amber-600"
                            title="Résoudre le doublon"
                          >
                            <Copy className="w-3.5 h-3.5" />
                          </Button>
                        )}

                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => handleOpenDeleteSingle(row)}
                          className="h-7 w-7 p-0 text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                          title="Supprimer cette question du staging"
                          aria-label={`Supprimer question #${row.row_number}`}
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        )}
      </div>

      {/* Row Count Footer */}
      {!loading && filteredRows.length > 0 && (
        <div className="text-xs text-muted-foreground flex items-center justify-between px-1">
          <span>
            Affichage de {filteredRows.length} sur {rows.length} question(s) au total
          </span>
          {selectedRowIds.size > 0 && (
            <span className="font-semibold text-primary">
              {selectedRowIds.size} sélectionnée(s)
            </span>
          )}
        </div>
      )}

      {/* --- PREVIEW DIALOG --- */}
      <Dialog open={previewModalOpen && !!previewRow} onOpenChange={setPreviewModalOpen}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          {previewRow && (
            <>
              <DialogHeader>
                <div className="flex items-center justify-between">
                  <DialogTitle className="text-base font-semibold">
                    Aperçu de la Question (Ligne #{previewRow.row_number})
                  </DialogTitle>
                  <Badge variant="outline">{getJobLabel(previewRow)}</Badge>
                </div>
              </DialogHeader>

              <div className="space-y-4 pt-2 text-xs">
                {/* Content Details */}
                <div className="p-3 bg-muted/30 rounded-lg space-y-2 border">
                  <div>
                    <span className="font-semibold text-muted-foreground block text-[11px] uppercase">Titre :</span>
                    <span className="font-medium text-foreground text-sm">
                      {previewRow.normalized_payload?.title || previewRow.raw_payload?.title || "Sans titre"}
                    </span>
                  </div>
                  <div>
                    <span className="font-semibold text-muted-foreground block text-[11px] uppercase">Énoncé / Prompt :</span>
                    <span className="text-sm font-semibold">
                      {previewRow.normalized_payload?.prompt || previewRow.raw_payload?.prompt}
                    </span>
                  </div>
                  {(previewRow.normalized_payload?.passage_text || previewRow.raw_payload?.passage_text) && (
                    <div>
                      <span className="font-semibold text-muted-foreground block text-[11px] uppercase">Texte support :</span>
                      <p className="whitespace-pre-wrap bg-background p-2 rounded border">
                        {previewRow.normalized_payload?.passage_text || previewRow.raw_payload?.passage_text}
                      </p>
                    </div>
                  )}

                  {/* Options */}
                  <div className="pt-2">
                    <span className="font-semibold text-muted-foreground block text-[11px] uppercase mb-1">
                      Options de réponse :
                    </span>
                    <div className="space-y-1.5">
                      {(previewRow.normalized_payload?.options || previewRow.raw_payload?.options || []).map(
                        (opt: any, i: number) => (
                          <div
                            key={i}
                            className={`p-2 rounded border flex items-start justify-between gap-2 ${
                              opt.is_correct
                                ? "border-emerald-500 bg-emerald-50/50 dark:bg-emerald-950/20"
                                : "bg-background"
                            }`}
                          >
                            <div>
                              <span className="font-medium">{opt.content || opt.text}</span>
                              {opt.distractor_rationale && (
                                <div className="text-[11px] text-muted-foreground italic mt-0.5">
                                  {opt.distractor_rationale}
                                </div>
                              )}
                            </div>
                            {opt.is_correct && (
                              <Badge className="bg-emerald-600 text-white text-[10px]">Correcte</Badge>
                            )}
                          </div>
                        )
                      )}
                    </div>
                  </div>

                  {/* Explanation */}
                  {(previewRow.normalized_payload?.explanation || previewRow.raw_payload?.explanation) && (
                    <div className="pt-2">
                      <span className="font-semibold text-muted-foreground block text-[11px] uppercase">
                        Explication pédagogique :
                      </span>
                      <p className="text-muted-foreground italic">
                        {previewRow.normalized_payload?.explanation || previewRow.raw_payload?.explanation}
                      </p>
                    </div>
                  )}
                </div>

                {/* Validation Errors if any */}
                {previewRow.validation_errors?.length > 0 && (
                  <div className="p-3 bg-destructive/10 border border-destructive/20 rounded-lg space-y-1 text-destructive">
                    <span className="font-semibold block uppercase text-[11px]">Erreurs détectées :</span>
                    <ul className="list-disc list-inside space-y-0.5">
                      {previewRow.validation_errors.map((err, i) => (
                        <li key={i}>{err.message}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              <DialogFooter>
                <Button variant="outline" size="sm" onClick={() => setPreviewModalOpen(false)}>
                  Fermer
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>

      {/* --- TAXONOMY REVIEW DIALOG --- */}
      <Dialog open={taxonomyModalOpen && !!taxonomyRow} onOpenChange={setTaxonomyModalOpen}>
        <DialogContent className="max-w-md">
          {taxonomyRow && (
            <>
              <DialogHeader>
                <DialogTitle className="text-base font-semibold">
                  Révision de la Taxonomie (Ligne #{taxonomyRow.row_number})
                </DialogTitle>
              </DialogHeader>

              <div className="space-y-3 py-2 text-xs">
                <div>
                  <label className="font-semibold text-muted-foreground block mb-1">Compétence Principale (Skill)</label>
                  <select
                    value={overrideSkillId}
                    onChange={(e) => setOverrideSkillId(e.target.value)}
                    className="w-full h-8 rounded border border-input bg-background px-2 text-xs text-foreground"
                  >
                    <option value="">Sélectionner une compétence...</option>
                    {skills.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name} ({s.code})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="font-semibold text-muted-foreground block mb-1">Sous-compétence (Subskill)</label>
                  <select
                    value={overrideSubskillId}
                    onChange={(e) => setOverrideSubskillId(e.target.value)}
                    className="w-full h-8 rounded border border-input bg-background px-2 text-xs text-foreground"
                  >
                    <option value="">Sélectionner une sous-compétence (optionnel)...</option>
                    {(skills.find((s) => s.id === overrideSkillId)?.subskills || []).map((sub: any) => (
                      <option key={sub.id} value={sub.id}>
                        {sub.name} ({sub.code})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <DialogFooter className="gap-2 sm:gap-0">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => handleSaveTaxonomy("reject")}
                  disabled={isUpdatingTaxonomy}
                >
                  Rejeter
                </Button>
                <Button
                  size="sm"
                  onClick={() => handleSaveTaxonomy("override")}
                  disabled={!overrideSkillId || isUpdatingTaxonomy}
                  className="bg-primary text-primary-foreground font-semibold"
                >
                  {isUpdatingTaxonomy ? <Loader2 className="w-3.5 h-3.5 animate-spin mr-1" /> : null}
                  Appliquer la Taxonomie
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>

      {/* --- DUPLICATE RESOLUTION DIALOG --- */}
      <Dialog open={duplicateModalOpen && !!duplicateRow} onOpenChange={setDuplicateModalOpen}>
        <DialogContent className="max-w-md">
          {duplicateRow && (
            <>
              <DialogHeader>
                <DialogTitle className="text-base font-semibold">
                  Résolution du Doublon (Ligne #{duplicateRow.row_number})
                </DialogTitle>
              </DialogHeader>

              <div className="py-2 text-xs space-y-2">
                <p className="text-muted-foreground">
                  Cette question a été identifiée comme potentiellement dupliquée d'un exercice existant dans la plateforme.
                </p>
                <div className="p-2.5 bg-muted/40 rounded border text-foreground font-medium">
                  {duplicateRow.normalized_payload?.prompt || duplicateRow.raw_payload?.prompt}
                </div>
              </div>

              <DialogFooter className="gap-2 sm:gap-0">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => handleSaveDuplicateResolution("skip")}
                  disabled={isResolvingDuplicate}
                >
                  Ignorer cette ligne (Skip)
                </Button>
                <Button
                  size="sm"
                  onClick={() => handleSaveDuplicateResolution("keep_as_new")}
                  disabled={isResolvingDuplicate}
                  className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold"
                >
                  {isResolvingDuplicate ? <Loader2 className="w-3.5 h-3.5 animate-spin mr-1" /> : null}
                  Conserver comme nouvel exercice
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>

      {/* --- COMMIT CONFIRMATION MODAL --- */}
      <Dialog open={commitModalOpen} onOpenChange={setCommitModalOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="text-base font-semibold">
              Validation et Importation dans la Bibliothèque
            </DialogTitle>
          </DialogHeader>

          <div className="py-2 text-xs space-y-3">
            {commitResult ? (
              <div className="p-3 bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 rounded-lg text-emerald-800 dark:text-emerald-300 space-y-1">
                <div className="font-semibold flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4" /> Importation réussie !
                </div>
                <p>
                  {commitResult.committed_count} question(s) créée(s) en tant que brouillons dans la banque d'exercices.
                </p>
                {commitResult.failed_count > 0 && (
                  <p className="text-destructive font-medium">
                    {commitResult.failed_count} ligne(s) ont échoué au commit.
                  </p>
                )}
              </div>
            ) : (
              <>
                <p className="text-muted-foreground leading-relaxed">
                  Vous êtes sur le point d'importer{" "}
                  <strong className="text-foreground">
                    {selectedRowIds.size > 0
                      ? `${selectedRowIds.size} question(s) sélectionnée(s)`
                      : `${metrics.ready} question(s) valide(s)`}
                  </strong>{" "}
                  dans la bibliothèque canonique d'exercices.
                </p>
                <div className="p-2.5 bg-muted/40 rounded border text-[11px] text-muted-foreground space-y-1">
                  <div>✓ Les questions seront créées à l'état de brouillon non publié.</div>
                  <div>✓ Vous pourrez les tester, modifier leurs rationales et les publier dans l'éditeur.</div>
                </div>
              </>
            )}
          </div>

          <DialogFooter className="gap-2 sm:gap-0">
            {commitResult ? (
              <Button size="sm" onClick={() => setCommitModalOpen(false)}>
                Fermer
              </Button>
            ) : (
              <>
                <Button variant="outline" size="sm" onClick={() => setCommitModalOpen(false)} disabled={isCommitting}>
                  Annuler
                </Button>
                <Button
                  size="sm"
                  onClick={handleExecuteCommit}
                  disabled={isCommitting}
                  className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold gap-1.5"
                >
                  {isCommitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileCheck2 className="w-3.5 h-3.5" />}
                  Confirmer et Importer
                </Button>
              </>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* --- SINGLE QUESTION DELETION CONFIRMATION DIALOG --- */}
      <Dialog open={deleteSingleModalOpen && !!rowToDelete} onOpenChange={setDeleteSingleModalOpen}>
        <DialogContent className="max-w-md">
          {rowToDelete && (
            <>
              <DialogHeader>
                <DialogTitle className="text-base font-semibold text-destructive flex items-center gap-2">
                  <Trash2 className="w-4 h-4" />
                  Supprimer la question #{rowToDelete.row_number}
                </DialogTitle>
              </DialogHeader>

              <div className="py-2 text-xs space-y-3">
                <p className="text-muted-foreground leading-relaxed">
                  Êtes-vous sûr de vouloir supprimer définitivement cette question du staging ?
                </p>
                <div className="p-2.5 bg-muted/40 rounded border space-y-1">
                  <div className="font-semibold text-foreground">
                    {rowToDelete.normalized_payload?.title || rowToDelete.raw_payload?.title || "Sans titre"}
                  </div>
                  <div className="text-muted-foreground line-clamp-2">
                    {rowToDelete.normalized_payload?.prompt || rowToDelete.raw_payload?.prompt}
                  </div>
                  <div className="text-[11px] text-muted-foreground/80 pt-1">
                    Lot d'origine : <span className="font-mono">{getJobLabel(rowToDelete)}</span>
                  </div>
                </div>

                <div className="p-2.5 bg-destructive/10 border border-destructive/20 rounded text-[11px] text-destructive space-y-1">
                  <div>⚠️ Cette action est irréversible dans le staging.</div>
                  <div>ℹ️ Si cette question est la dernière du lot, le lot parent sera automatiquement nettoyé.</div>
                  <div>ℹ️ Si cette question a déjà été commise dans la bibliothèque, l'exercice existant restera préservé.</div>
                </div>
              </div>

              <DialogFooter className="gap-2 sm:gap-0">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setDeleteSingleModalOpen(false)}
                  disabled={isDeleting}
                >
                  Annuler
                </Button>
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={handleConfirmDeleteSingle}
                  disabled={isDeleting}
                  className="font-semibold gap-1.5"
                >
                  {isDeleting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
                  Supprimer définitivement
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>

      {/* --- BATCH DELETION CONFIRMATION DIALOG --- */}
      <Dialog open={deleteBatchModalOpen} onOpenChange={setDeleteBatchModalOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="text-base font-semibold text-destructive flex items-center gap-2">
              <Trash2 className="w-4 h-4" />
              Supprimer la sélection ({selectedRowIds.size})
            </DialogTitle>
          </DialogHeader>

          <div className="py-2 text-xs space-y-3">
            <p className="text-muted-foreground leading-relaxed">
              Êtes-vous sûr de vouloir supprimer définitivement les{" "}
              <strong className="text-foreground">{selectedRowIds.size} question(s) sélectionnée(s)</strong> du staging ?
            </p>

            <div className="p-2.5 bg-destructive/10 border border-destructive/20 rounded text-[11px] text-destructive space-y-1">
              <div>⚠️ Les questions sélectionnées seront définitivement supprimées du staging.</div>
              <div>ℹ️ Tout lot dont l'ensemble des questions est supprimé sera automatiquement nettoyé.</div>
              <div>ℹ️ Les exercices déjà commis dans la bibliothèque ne seront pas affectés.</div>
            </div>
          </div>

          <DialogFooter className="gap-2 sm:gap-0">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDeleteBatchModalOpen(false)}
              disabled={isDeleting}
            >
              Annuler
            </Button>
            <Button
              variant="destructive"
              size="sm"
              onClick={handleConfirmDeleteBatch}
              disabled={isDeleting}
              className="font-semibold gap-1.5"
            >
              {isDeleting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
              Supprimer {selectedRowIds.size} question(s)
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
};
