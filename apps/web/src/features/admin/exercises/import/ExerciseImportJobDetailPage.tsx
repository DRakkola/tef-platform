import React, { useEffect, useState } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { AdminLayout } from "../../AdminLayout";
import {
  fetchExerciseImportJob,
  fetchExerciseImportRows,
  resolveJobTaxonomy,
  reviewRowTaxonomy,
  detectJobDuplicates,
  resolveRowDuplicate,
  fetchJobCommitEligibility,
  commitExerciseImportJob,
  fetchSkills,
  deleteExerciseImportJob,
} from "../../api";
import type {
  ExerciseImportJobItem,
  ExerciseImportRowItem,
  JobCommitEligibilityResult,
  JobCommitResult,
  SkillItem,
} from "../../types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from "@/components/ui/table";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  ArrowLeft,
  Sparkles,
  CopyCheck,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  Loader2,
  Eye,
  RefreshCw,
  Search,
  Check,
  X,
  FileCheck2,
  Send,
  ExternalLink,
  Trash2,
} from "lucide-react";

export const ExerciseImportJobDetailPage: React.FC = () => {
  const { jobId } = useParams<{ jobId: string }>();
  const navigate = useNavigate();

  // State
  const [job, setJob] = useState<ExerciseImportJobItem | null>(null);
  const [rows, setRows] = useState<ExerciseImportRowItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [skills, setSkills] = useState<SkillItem[]>([]);
  const [msg, setMsg] = useState<{ type: "success" | "error" | "info"; text: string } | null>(null);

  // Lot Deletion State
  const [deleteJobModalOpen, setDeleteJobModalOpen] = useState(false);
  const [isDeletingJob, setIsDeletingJob] = useState(false);

  const handleDeleteJob = async () => {
    if (!jobId) return;
    setIsDeletingJob(true);
    try {
      await deleteExerciseImportJob(jobId);
      navigate("/admin/exercises/import");
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de la suppression du lot." });
      setIsDeletingJob(false);
      setDeleteJobModalOpen(false);
    }
  };

  // Filters
  const [searchTerm, setSearchTerm] = useState("");
  const [rowStatusFilter, setRowStatusFilter] = useState("all");
  const [taxonomyStatusFilter, setTaxonomyStatusFilter] = useState("all");
  const [duplicateStatusFilter, setDuplicateStatusFilter] = useState("all");

  // Pipeline Action Loading States
  const [isResolvingTaxonomy, setIsResolvingTaxonomy] = useState(false);
  const [isDetectingDuplicates, setIsDetectingDuplicates] = useState(false);

  // Drawer / Review Row State
  const [selectedRow, setSelectedRow] = useState<ExerciseImportRowItem | null>(null);
  const [reviewModalOpen, setReviewModalOpen] = useState(false);
  const [overrideSkillId, setOverrideSkillId] = useState("");
  const [overrideSubskillId, setOverrideSubskillId] = useState("");
  const [isReviewingRow, setIsReviewingRow] = useState(false);

  // Commit Modal State
  const [commitModalOpen, setCommitModalOpen] = useState(false);
  const [commitEligibility, setCommitEligibility] = useState<JobCommitEligibilityResult | null>(null);
  const [isCheckingEligibility, setIsCheckingEligibility] = useState(false);
  const [confirmCommitChecked, setConfirmCommitChecked] = useState(false);
  const [isCommitting, setIsCommitting] = useState(false);
  const [commitResult, setCommitResult] = useState<JobCommitResult | null>(null);

  const loadJobData = async () => {
    if (!jobId) return;
    setLoading(true);
    setMsg(null);
    try {
      const jobData = await fetchExerciseImportJob(jobId);
      setJob(jobData);

      try {
        const [rowsData, skillsData] = await Promise.all([
          fetchExerciseImportRows(jobId, { page_size: 100 }),
          fetchSkills().catch(() => []),
        ]);
        setRows(rowsData.items || []);
        setSkills((skillsData || []).filter((s) => s.is_active !== false));
      } catch (rowErr: any) {
        setMsg({ type: "error", text: rowErr.message || "Erreur de chargement des lignes du lot." });
      }
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Erreur de chargement du lot d'importation." });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadJobData();
  }, [jobId]);

  // Taxonomy resolution
  const handleResolveTaxonomy = async () => {
    if (!jobId) return;
    setIsResolvingTaxonomy(true);
    setMsg(null);
    try {
      const res = await resolveJobTaxonomy(jobId, {
        provider: "mock",
        model: "gemini-2.5-flash",
      });
      setMsg({
        type: "success",
        text: `Taxonomie traitée : ${res.suggested_count || 0} suggestion(s) générée(s).`,
      });
      await loadJobData();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de l'auto-tagging taxonomique." });
    } finally {
      setIsResolvingTaxonomy(false);
    }
  };

  // Duplicate detection
  const handleDetectDuplicates = async () => {
    if (!jobId) return;
    setIsDetectingDuplicates(true);
    setMsg(null);
    try {
      const res = await detectJobDuplicates(jobId);
      setMsg({
        type: "success",
        text: `Détection des doublons terminée : ${res.flagged_duplicates || 0} doublon(s) identifié(s).`,
      });
      await loadJobData();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de la détection des doublons." });
    } finally {
      setIsDetectingDuplicates(false);
    }
  };

  // Open row review
  const handleOpenRowReview = async (row: ExerciseImportRowItem) => {
    setSelectedRow(row);
    setOverrideSkillId(row.taxonomy_suggested_skill_id || "");
    setOverrideSubskillId(row.taxonomy_suggested_subskill_id || "");
    setReviewModalOpen(true);
  };

  // Row taxonomy review actions
  const handleTaxonomyAction = async (action: "accept" | "reject" | "override") => {
    if (!selectedRow) return;
    setIsReviewingRow(true);
    try {
      const updated = await reviewRowTaxonomy(selectedRow.id, {
        action,
        skill_id: action === "override" ? overrideSkillId : undefined,
        subskill_id: action === "override" ? (overrideSubskillId || undefined) : undefined,
      });
      setSelectedRow(updated);
      setRows((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      setMsg({ type: "success", text: `Taxonomie de la ligne #${selectedRow.row_index} mise à jour (${action}).` });
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de la révision taxonomique." });
    } finally {
      setIsReviewingRow(false);
    }
  };

  // Row duplicate resolution action
  const handleDuplicateResolution = async (resolution: "keep_as_new" | "skip") => {
    if (!selectedRow) return;
    setIsReviewingRow(true);
    try {
      const updated = await resolveRowDuplicate(selectedRow.id, { resolution });
      setSelectedRow(updated);
      setRows((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      setMsg({ type: "success", text: `Résolution doublon pour la ligne #${selectedRow.row_index} : ${resolution}.` });
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de la résolution du doublon." });
    } finally {
      setIsReviewingRow(false);
    }
  };

  // Open Commit Modal
  const handleOpenCommitModal = async () => {
    if (!jobId) return;
    setCommitModalOpen(true);
    setIsCheckingEligibility(true);
    setCommitResult(null);
    setConfirmCommitChecked(false);
    try {
      const el = await fetchJobCommitEligibility(jobId);
      setCommitEligibility(el);
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Erreur lors de la vérification de l'éligibilité." });
    } finally {
      setIsCheckingEligibility(false);
    }
  };

  // Execute Batch Commit
  const handleExecuteCommit = async () => {
    if (!jobId) return;
    setIsCommitting(true);
    try {
      const res = await commitExerciseImportJob(jobId, {});
      setCommitResult(res);
      setMsg({
        type: "success",
        text: `Lot validé et commis : ${res.committed_count} brouillon(s) d'exercice créé(s).`,
      });
      await loadJobData();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de l'opération de commit du lot." });
    } finally {
      setIsCommitting(false);
    }
  };

  // Filtered rows
  const filteredRows = rows.filter((r) => {
    if (searchTerm.trim()) {
      const term = searchTerm.toLowerCase();
      const matchTitle = r.raw_payload?.title?.toLowerCase().includes(term);
      const matchPrompt = r.raw_payload?.prompt?.toLowerCase().includes(term);
      if (!matchTitle && !matchPrompt) return false;
    }
    if (rowStatusFilter !== "all" && r.status !== rowStatusFilter) {
      return false;
    }
    if (taxonomyStatusFilter !== "all" && r.taxonomy_status !== taxonomyStatusFilter) {
      return false;
    }
    if (duplicateStatusFilter !== "all" && r.duplicate_status !== duplicateStatusFilter) {
      return false;
    }
    return true;
  });

  if (loading && !job) {
    return (
      <AdminLayout headerTitle="Détails du Lot d'Importation">
        <div className="flex flex-col items-center justify-center min-h-[300px]">
          <Loader2 className="w-8 h-8 animate-spin text-primary mb-2" />
          <p className="text-sm text-muted-foreground">Chargement des détails du lot...</p>
        </div>
      </AdminLayout>
    );
  }

  if (!job) {
    return (
      <AdminLayout headerTitle="Lot non trouvé">
        <div className="text-center py-12 max-w-lg mx-auto space-y-4">
          {msg && (
            <div className="p-3 rounded-md flex items-center gap-2 text-sm border bg-destructive/10 text-destructive border-destructive/20 text-left">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{msg.text}</span>
            </div>
          )}
          <p className="text-muted-foreground">
            {msg ? "Impossible de charger ce lot d'importation." : "Le lot d'importation demandé n'existe pas."}
          </p>
          <div className="flex items-center justify-center gap-3">
            <Button variant="outline" onClick={loadJobData}>
              <RefreshCw className="w-4 h-4 mr-2" /> Réessayer
            </Button>
            <Button asChild variant="outline">
              <Link to="/admin/exercises/import">
                <ArrowLeft className="w-4 h-4 mr-2" /> Retour au studio d'import
              </Link>
            </Button>
          </div>
        </div>
      </AdminLayout>
    );
  }

  return (
    <AdminLayout
      headerTitle={`Lot d'Importation : ${job.filename || job.id.slice(0, 8)}`}
      headerActions={
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" asChild>
            <Link to="/admin/exercises/import">
              <ArrowLeft className="w-4 h-4 mr-1.5" />
              Lots
            </Link>
          </Button>
          <Button variant="outline" size="sm" onClick={loadJobData} disabled={loading}>
            <RefreshCw className={`w-4 h-4 mr-1.5 ${loading ? "animate-spin" : ""}`} />
            Actualiser
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setDeleteJobModalOpen(true)}
            className="text-destructive hover:bg-destructive/10 border-destructive/30"
          >
            <Trash2 className="w-4 h-4 mr-1.5" />
            Supprimer ce Lot
          </Button>
          <Button
            size="sm"
            onClick={handleOpenCommitModal}
            className="bg-emerald-600 hover:bg-emerald-700 text-white"
          >
            <FileCheck2 className="w-4 h-4 mr-1.5" />
            Valider et Importer le Lot
          </Button>
        </div>
      }
    >
      {/* Alert Notification */}
      {msg && (
        <div
          className={`p-3 rounded-md flex items-center gap-2 text-sm border ${
            msg.type === "success"
              ? "bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/30 dark:text-emerald-300 dark:border-emerald-800"
              : msg.type === "error"
              ? "bg-destructive/10 text-destructive border-destructive/20"
              : "bg-blue-50 text-blue-800 border-blue-200"
          }`}
        >
          {msg.type === "success" ? (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          ) : (
            <AlertCircle className="w-4 h-4 shrink-0" />
          )}
          <span>{msg.text}</span>
        </div>
      )}

      {/* Summary Metrics */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Lignes Totales</span>
          <div className="mt-1 font-semibold text-base">{job.total_rows}</div>
        </Card>
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Lignes Valides</span>
          <div className="mt-1 font-semibold text-base text-emerald-600">{job.valid_rows}</div>
        </Card>
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Erreurs Format</span>
          <div className="mt-1 font-semibold text-base text-destructive">{job.error_rows}</div>
        </Card>
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Format</span>
          <div className="mt-1 font-mono uppercase text-xs font-semibold">{job.format}</div>
        </Card>
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Doublons</span>
          <div className="mt-1 font-semibold text-base text-amber-600">
            {rows.filter((r) => r.duplicate_status && r.duplicate_status !== "unique").length}
          </div>
        </Card>
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Prêtes au Commit</span>
          <div className="mt-1 font-semibold text-base text-blue-600">{job.ready_rows ?? 0}</div>
        </Card>
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Commises</span>
          <div className="mt-1 font-semibold text-base text-emerald-700">{job.committed_rows ?? 0}</div>
        </Card>
      </div>

      {/* Pipeline Toolbar */}
      <Card className="p-4 bg-muted/20 border-dashed">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-0.5">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Actions du Pipeline de Staging
            </h4>
            <p className="text-xs text-muted-foreground">
              Exécutez l'alignement taxonomique ou la détection de doublons sur l'ensemble du lot avant le commit final.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={isResolvingTaxonomy}
              onClick={handleResolveTaxonomy}
              className="text-xs"
            >
              {isResolvingTaxonomy ? (
                <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" />
              ) : (
                <Sparkles className="w-3.5 h-3.5 mr-1.5 text-primary" />
              )}
              Vérifier la taxonomie (IA)
            </Button>

            <Button
              variant="outline"
              size="sm"
              disabled={isDetectingDuplicates}
              onClick={handleDetectDuplicates}
              className="text-xs"
            >
              {isDetectingDuplicates ? (
                <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" />
              ) : (
                <CopyCheck className="w-3.5 h-3.5 mr-1.5 text-amber-600" />
              )}
              Détecter les doublons
            </Button>

            <Button
              size="sm"
              onClick={handleOpenCommitModal}
              className="bg-emerald-600 hover:bg-emerald-700 text-white text-xs"
            >
              <FileCheck2 className="w-3.5 h-3.5 mr-1.5" />
              Vérifier & Valider le lot
            </Button>
          </div>
        </div>
      </Card>

      {/* Staging Rows Filters & Table */}
      <Card>
        <CardHeader className="pb-3 border-b flex flex-wrap gap-3 items-center justify-between">
          <div>
            <CardTitle className="text-base font-semibold">Lignes en Staging ({filteredRows.length})</CardTitle>
            <p className="text-xs text-muted-foreground">Inspectez chaque ligne, révisez la taxonomie et résolvez les doublons.</p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Search */}
            <div className="relative w-48">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-muted-foreground" />
              <Input
                placeholder="Rechercher prompt..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="pl-8 h-8 text-xs"
              />
            </div>

            {/* Row Status filter */}
            <select
              value={rowStatusFilter}
              onChange={(e) => setRowStatusFilter(e.target.value)}
              className="h-8 px-2 rounded-md border border-input bg-background text-xs"
            >
              <option value="all">Tous les statuts de ligne</option>
              <option value="validated">Validée</option>
              <option value="pending_review">En attente de révision</option>
              <option value="rejected">Rejetée</option>
              <option value="committed">Commise</option>
              <option value="failed">Échouée</option>
            </select>

            {/* Taxonomy status filter */}
            <select
              value={taxonomyStatusFilter}
              onChange={(e) => setTaxonomyStatusFilter(e.target.value)}
              className="h-8 px-2 rounded-md border border-input bg-background text-xs"
            >
              <option value="all">Toutes taxonomies</option>
              <option value="suggested">Suggérée</option>
              <option value="verified">Vérifiée</option>
              <option value="review_needed">Révision requise</option>
              <option value="rejected">Rejetée</option>
            </select>

            {/* Duplicate status filter */}
            <select
              value={duplicateStatusFilter}
              onChange={(e) => setDuplicateStatusFilter(e.target.value)}
              className="h-8 px-2 rounded-md border border-input bg-background text-xs"
            >
              <option value="all">Tous doublons</option>
              <option value="unique">Unique</option>
              <option value="duplicate_prompt">Doublon Énoncé</option>
              <option value="duplicate_semantic">Doublon Sémantique</option>
              <option value="duplicate_external_id">Doublon ID externe</option>
            </select>
          </div>
        </CardHeader>

        <CardContent className="p-0">
          {filteredRows.length === 0 ? (
            <div className="py-12 text-center text-muted-foreground text-xs">
              Aucune ligne ne correspond aux filtres appliqués.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader className="bg-muted/50 border-b">
                  <TableRow>
                    <TableHead className="py-3 px-4 font-semibold"># Ligne</TableHead>
                    <TableHead className="py-3 px-4 font-semibold">Énoncé / Titre</TableHead>
                    <TableHead className="py-3 px-4 font-semibold">Niveau / Catégorie</TableHead>
                    <TableHead className="py-3 px-4 font-semibold">Taxonomie</TableHead>
                    <TableHead className="py-3 px-4 font-semibold">Doublon</TableHead>
                    <TableHead className="py-3 px-4 font-semibold">Statut Ligne</TableHead>
                    <TableHead className="py-3 px-4 text-right font-semibold">Action</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filteredRows.map((row) => {
                    const payload = row.raw_payload || {};
                    const isDup = row.duplicate_status && row.duplicate_status !== "unique";
                    return (
                      <TableRow key={row.id} className="hover:bg-muted/30 transition-colors">
                        <TableCell className="py-3 px-4 font-mono font-semibold">
                          #{row.row_index}
                        </TableCell>
                        <TableCell className="py-3 px-4 max-w-xs">
                          <div className="font-semibold text-foreground truncate">
                            {payload.title || "Sans titre"}
                          </div>
                          <div className="text-muted-foreground truncate text-[11px]">
                            {payload.prompt || "Sans énoncé"}
                          </div>
                        </TableCell>
                        <TableCell className="py-3 px-4">
                          <div className="flex items-center gap-1.5">
                            <Badge variant="outline" className="text-[10px] font-semibold">
                              {payload.level || "B2"}
                            </Badge>
                            <span className="capitalize text-muted-foreground">{payload.category || "grammar"}</span>
                          </div>
                        </TableCell>
                        <TableCell className="py-3 px-4">
                          {row.taxonomy_suggested_skill_id ? (
                            <div className="space-y-0.5">
                              <Badge
                                variant={row.taxonomy_status === "verified" ? "default" : "secondary"}
                                className="text-[10px]"
                              >
                                {row.taxonomy_status || "suggéré"}
                              </Badge>
                              {row.taxonomy_confidence && (
                                <div className="text-[10px] text-muted-foreground">
                                  Confiance: {(row.taxonomy_confidence * 100).toFixed(0)}%
                                </div>
                              )}
                            </div>
                          ) : (
                            <span className="text-muted-foreground italic text-[11px]">Non assignée</span>
                          )}
                        </TableCell>
                        <TableCell className="py-3 px-4">
                          {isDup ? (
                            <Badge variant="outline" className="bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/30 text-[10px]">
                              {row.duplicate_status}
                            </Badge>
                          ) : (
                            <Badge variant="outline" className="bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20 text-[10px]">
                              Unique
                            </Badge>
                          )}
                        </TableCell>
                        <TableCell className="py-3 px-4">
                          {row.status === "committed" ? (
                            <Badge className="bg-emerald-600 text-white text-[10px]">Commis</Badge>
                          ) : row.status === "validated" ? (
                            <Badge variant="outline" className="text-emerald-600 border-emerald-300 text-[10px]">Validée</Badge>
                          ) : row.status === "rejected" ? (
                            <Badge variant="destructive" className="text-[10px]">Rejetée</Badge>
                          ) : (
                            <Badge variant="secondary" className="text-[10px]">{row.status}</Badge>
                          )}
                        </TableCell>
                        <TableCell className="py-3 px-4 text-right">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => handleOpenRowReview(row)}
                            className="h-7 text-xs"
                          >
                            <Eye className="w-3.5 h-3.5 mr-1" /> Examiner
                          </Button>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Row Review Drawer / Dialog */}
      <Dialog open={reviewModalOpen} onOpenChange={setReviewModalOpen}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          {selectedRow && (
            <>
              <DialogHeader>
                <div className="flex items-center justify-between">
                  <DialogTitle className="text-base font-semibold">
                    Examen de la Ligne #{selectedRow.row_index}
                  </DialogTitle>
                  <Badge variant="outline">{selectedRow.status}</Badge>
                </div>
              </DialogHeader>

              <div className="space-y-4 pt-2 text-xs">
                {/* Content Details */}
                <div className="p-3 bg-muted/30 rounded-lg space-y-2 border">
                  <div>
                    <span className="font-semibold text-muted-foreground block text-[11px] uppercase">Titre :</span>
                    <span className="font-medium text-foreground text-sm">{selectedRow.raw_payload?.title || "Sans titre"}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-muted-foreground block text-[11px] uppercase">Énoncé :</span>
                    <span className="text-sm font-semibold">{selectedRow.raw_payload?.prompt}</span>
                  </div>
                  {selectedRow.raw_payload?.passage_text && (
                    <div>
                      <span className="font-semibold text-muted-foreground block text-[11px] uppercase">Texte support :</span>
                      <p className="whitespace-pre-wrap bg-background p-2 rounded border">{selectedRow.raw_payload.passage_text}</p>
                    </div>
                  )}

                  {/* Options */}
                  <div className="pt-2">
                    <span className="font-semibold text-muted-foreground block text-[11px] uppercase mb-1">Options de réponse :</span>
                    <div className="space-y-1.5">
                      {(selectedRow.raw_payload?.options_payload || selectedRow.raw_payload?.options || []).map((opt: any, i: number) => (
                        <div
                          key={i}
                          className={`p-2 rounded border flex items-start justify-between gap-2 ${
                            opt.is_correct ? "border-emerald-500 bg-emerald-50/50 dark:bg-emerald-950/20" : "bg-background"
                          }`}
                        >
                          <div>
                            <span className="font-medium">{opt.content || opt.text}</span>
                            {opt.rationale && (
                              <div className="text-[11px] text-muted-foreground italic mt-0.5">
                                {opt.rationale}
                              </div>
                            )}
                          </div>
                          {opt.is_correct && (
                            <Badge className="bg-emerald-600 text-[10px]">Correcte</Badge>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Taxonomy Review Section */}
                <div className="p-3 border rounded-lg space-y-3 bg-primary/5 border-primary/20">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-sm flex items-center gap-1.5 text-foreground">
                      <Sparkles className="w-4 h-4 text-primary" /> Alignement Taxonomique
                    </span>
                    <Badge variant="outline" className="text-xs">
                      {selectedRow.taxonomy_status || "non évalué"}
                    </Badge>
                  </div>

                  {selectedRow.taxonomy_suggested_skill_id && (
                    <div className="text-xs space-y-1">
                      <div>
                        <span className="text-muted-foreground">Compétence suggérée : </span>
                        <span className="font-semibold">{selectedRow.taxonomy_suggested_skill_id}</span>
                        {selectedRow.taxonomy_confidence && (
                          <span className="text-muted-foreground ml-2">
                            (Confiance : {(selectedRow.taxonomy_confidence * 100).toFixed(0)}%)
                          </span>
                        )}
                      </div>
                      {selectedRow.taxonomy_reasoning && (
                        <div className="text-muted-foreground italic">
                          Justification : {selectedRow.taxonomy_reasoning}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Manual Override selector */}
                  <div className="grid grid-cols-2 gap-2 pt-2 border-t">
                    <div>
                      <label className="text-[11px] font-semibold text-muted-foreground block mb-1">
                        Compétence manuelle (Override)
                      </label>
                      <select
                        value={overrideSkillId}
                        onChange={(e) => setOverrideSkillId(e.target.value)}
                        className="w-full h-8 px-2 rounded border border-input bg-background text-xs"
                      >
                        <option value="">-- Choisir une compétence --</option>
                        {skills.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.name} ({s.code})
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label className="text-[11px] font-semibold text-muted-foreground block mb-1">
                        Sous-compétence (Optionnel)
                      </label>
                      <select
                        value={overrideSubskillId}
                        onChange={(e) => setOverrideSubskillId(e.target.value)}
                        disabled={!overrideSkillId}
                        className="w-full h-8 px-2 rounded border border-input bg-background text-xs"
                      >
                        <option value="">-- Sous-compétence --</option>
                        {skills
                          .find((s) => s.id === overrideSkillId)
                          ?.subskills?.map((sub) => (
                            <option key={sub.id} value={sub.id}>
                              {sub.name}
                            </option>
                          ))}
                      </select>
                    </div>
                  </div>

                  {/* Actions for taxonomy */}
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={isReviewingRow}
                      onClick={() => handleTaxonomyAction("accept")}
                      className="text-xs h-7 text-emerald-700 hover:bg-emerald-50"
                    >
                      <Check className="w-3 h-3 mr-1" /> Accepter la suggestion
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={isReviewingRow || !overrideSkillId}
                      onClick={() => handleTaxonomyAction("override")}
                      className="text-xs h-7 text-primary hover:bg-primary/10"
                    >
                      <FileCheck2 className="w-3 h-3 mr-1" /> Remplacer (Override)
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={isReviewingRow}
                      onClick={() => handleTaxonomyAction("reject")}
                      className="text-xs h-7 text-destructive hover:bg-destructive/10"
                    >
                      <X className="w-3 h-3 mr-1" /> Rejeter la suggestion
                    </Button>
                  </div>
                </div>

                {/* Duplicate Resolution Section if flagged */}
                {selectedRow.duplicate_status && selectedRow.duplicate_status !== "unique" && (
                  <div className="p-3 border rounded-lg space-y-2 bg-amber-50/50 dark:bg-amber-950/20 border-amber-300 dark:border-amber-800">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-sm flex items-center gap-1.5 text-amber-800 dark:text-amber-300">
                        <AlertTriangle className="w-4 h-4" /> Doublon Potentiel Détecté
                      </span>
                      <Badge variant="outline" className="border-amber-400 text-amber-700 text-xs">
                        {selectedRow.duplicate_status}
                      </Badge>
                    </div>
                    {selectedRow.duplicate_matched_exercise_id && (
                      <div className="text-xs text-muted-foreground">
                        Exercice existant correspondant :{" "}
                        <Link
                          to={`/admin/exercises/${selectedRow.duplicate_matched_exercise_id}`}
                          target="_blank"
                          className="font-mono text-primary underline"
                        >
                          {selectedRow.duplicate_matched_exercise_id}
                        </Link>
                      </div>
                    )}
                    <div className="flex items-center gap-2 pt-1">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={isReviewingRow}
                        onClick={() => handleDuplicateResolution("keep_as_new")}
                        className="text-xs h-7"
                      >
                        Conserver comme nouvel exercice
                      </Button>
                      <Button
                        size="sm"
                        variant="destructive"
                        disabled={isReviewingRow}
                        onClick={() => handleDuplicateResolution("skip")}
                        className="text-xs h-7"
                      >
                        Ignorer / Ne pas importer
                      </Button>
                    </div>
                  </div>
                )}
              </div>

              <DialogFooter>
                <Button variant="outline" size="sm" onClick={() => setReviewModalOpen(false)}>
                  Fermer
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>

      {/* Batch Commit Modal */}
      <Dialog open={commitModalOpen} onOpenChange={setCommitModalOpen}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle className="text-base font-semibold flex items-center gap-2">
              <FileCheck2 className="w-5 h-5 text-emerald-600" />
              Validation et Commit du Lot
            </DialogTitle>
          </DialogHeader>

          {isCheckingEligibility ? (
            <div className="py-8 text-center space-y-2">
              <Loader2 className="w-6 h-6 animate-spin text-primary mx-auto" />
              <p className="text-xs text-muted-foreground">Vérification de l'éligibilité des lignes...</p>
            </div>
          ) : commitResult ? (
            <div className="space-y-4 py-3">
              <div className="p-3 bg-emerald-50 text-emerald-800 rounded-md border border-emerald-200 text-sm">
                <span className="font-semibold block mb-1">Importation terminée avec succès !</span>
                <p className="text-xs">
                  {commitResult.committed_count} exercice(s) ont été créés avec le statut <strong>brouillon</strong>.
                </p>
              </div>

              {commitResult.created_exercises && commitResult.created_exercises.length > 0 && (
                <div className="space-y-2 max-h-48 overflow-y-auto border rounded p-2 text-xs">
                  <span className="font-semibold text-muted-foreground block text-[11px] uppercase">
                    Exercices créés :
                  </span>
                  {commitResult.created_exercises.map((item: any, idx: number) => (
                    <div key={idx} className="flex items-center justify-between py-1 border-b last:border-0">
                      <span className="truncate max-w-[260px] font-medium">{item.title}</span>
                      <Link
                        to={`/admin/exercises/${item.id}`}
                        target="_blank"
                        className="text-primary hover:underline flex items-center gap-1 text-[11px]"
                      >
                        Voir <ExternalLink className="w-3 h-3" />
                      </Link>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-4 py-2 text-xs">
              {commitEligibility && (
                <div className="space-y-3">
                  <div className="grid grid-cols-3 gap-2 text-center">
                    <div className="p-2.5 rounded bg-muted/40 border">
                      <span className="text-[10px] text-muted-foreground uppercase block font-medium">Lignes du lot</span>
                      <span className="text-base font-semibold">{commitEligibility.total_rows}</span>
                    </div>
                    <div className="p-2.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200">
                      <span className="text-[10px] uppercase block font-medium">Éligibles</span>
                      <span className="text-base font-bold">{commitEligibility.eligible_rows}</span>
                    </div>
                    <div className="p-2.5 rounded bg-amber-50 text-amber-800 border border-amber-200">
                      <span className="text-[10px] uppercase block font-medium">Non éligibles</span>
                      <span className="text-base font-bold">{commitEligibility.ineligible_rows ?? commitEligibility.blocked_rows ?? 0}</span>
                    </div>
                  </div>

                  {(commitEligibility.ineligible_rows ?? commitEligibility.blocked_rows ?? 0) > 0 && (
                    <div className="p-2.5 bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-800 rounded text-amber-800 dark:text-amber-300 text-[11px] space-y-1">
                      <span className="font-semibold block">Attention :</span>
                      <span>
                        {commitEligibility.ineligible_rows ?? commitEligibility.blocked_rows ?? 0} ligne(s) ne sont pas prêtes pour le commit (erreurs de validation, taxonomie non vérifiée ou doublon non résolu). Elles seront ignorées lors de ce commit.
                      </span>
                    </div>
                  )}

                  <label className="flex items-start gap-2.5 p-3 rounded-lg border bg-muted/20 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={confirmCommitChecked}
                      onChange={(e) => setConfirmCommitChecked(e.target.checked)}
                      className="mt-0.5 rounded border-input"
                    />
                    <div className="text-xs">
                      <span className="font-semibold text-foreground block">
                        Confirmer l'importation de {commitEligibility.eligible_rows} exercice(s)
                      </span>
                      <span className="text-muted-foreground">
                        Les exercices créés seront enregistrés avec le statut <strong>brouillon</strong> non publié.
                      </span>
                    </div>
                  </label>
                </div>
              )}
            </div>
          )}

          <DialogFooter>
            {commitResult ? (
              <Button size="sm" onClick={() => setCommitModalOpen(false)}>
                Fermer
              </Button>
            ) : (
              <>
                <Button variant="outline" size="sm" onClick={() => setCommitModalOpen(false)}>
                  Annuler
                </Button>
                <Button
                  size="sm"
                  disabled={!confirmCommitChecked || isCommitting || !commitEligibility?.eligible_rows}
                  onClick={handleExecuteCommit}
                  className="bg-emerald-600 hover:bg-emerald-700 text-white text-xs"
                >
                  {isCommitting ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" />
                      Commit en cours...
                    </>
                  ) : (
                    <>
                      <Send className="w-3.5 h-3.5 mr-1.5" />
                      Exécuter le commit ({commitEligibility?.eligible_rows || 0})
                    </>
                  )}
                </Button>
              </>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Lot Deletion Confirmation Dialog */}
      <Dialog open={deleteJobModalOpen} onOpenChange={setDeleteJobModalOpen}>
        <DialogContent className="max-w-md">
          {job && (
            <>
              <DialogHeader>
                <DialogTitle className="text-base font-semibold text-destructive flex items-center gap-2">
                  <Trash2 className="w-4 h-4" />
                  Supprimer définitivement ce lot
                </DialogTitle>
              </DialogHeader>

              <div className="py-2 text-xs space-y-3">
                <p className="text-muted-foreground leading-relaxed">
                  Êtes-vous sûr de vouloir supprimer définitivement le lot{" "}
                  <strong className="text-foreground">{job.filename || job.id}</strong> et l'ensemble de ses{" "}
                  <strong className="text-foreground">{rows.length} question(s)</strong> en staging ?
                </p>

                <div className="p-2.5 bg-destructive/10 border border-destructive/20 rounded text-[11px] text-destructive space-y-1">
                  <div>⚠️ Cette action supprimera irrémédiablement le lot et toutes ses lignes du staging.</div>
                  <div>ℹ️ Les exercices déjà commis dans la bibliothèque d'exercices resteront préservés.</div>
                </div>
              </div>

              <DialogFooter className="gap-2 sm:gap-0">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setDeleteJobModalOpen(false)}
                  disabled={isDeletingJob}
                >
                  Annuler
                </Button>
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={handleDeleteJob}
                  disabled={isDeletingJob}
                  className="font-semibold gap-1.5"
                >
                  {isDeletingJob ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
                  Supprimer le lot définitivement
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>
    </AdminLayout>
  );
};
