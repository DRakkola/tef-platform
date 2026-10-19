import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Dumbbell,
  Plus,
  GitFork,
  CheckCircle,
  AlertCircle,
  Sparkles,
  Loader2,
  Info,
  Radio,
  Upload,
  Eye,
  Edit,
  Archive,
  Search,
  Copy,
  Check,
  RefreshCw,
  BookOpen,
  Table2,
  LayoutGrid,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { AdminLayout } from "./AdminLayout";
import {
  fetchExercises,
  publishExercise,
  forkExerciseVersion,
  archiveExercise,
  fetchSkills,
  generateExerciseBatch,
  fetchExerciseImportJobs,
} from "./api";
import type {
  ExerciseItem,
  SkillItem,
  AIBatchQuestionGenerationRequest,
  AIBatchQuestionGenerationResponse,
  ExerciseImportJobItem,
} from "./types";
import { Button } from "@/components/ui/button";
import { UnifiedStagedQuestionsTable } from "./exercises/import/UnifiedStagedQuestionsTable";
import { ExercisePreviewCard } from "./exercises/components/ExercisePreviewCard";
import { DrillExercisesTable } from "./exercises/components/DrillExercisesTable";
import { BulkActionsDock } from "./exercises/components/BulkActionsDock";

export const ExercisesListPage: React.FC = () => {
  const [exercises, setExercises] = useState<ExerciseItem[]>([]);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [levelFilter, setLevelFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [skillFilter, setSkillFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [msg, setMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Multi-select state (table view only)
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [isBulkActing, setIsBulkActing] = useState(false);

  // Available canonical skills for AI Generation and tagging
  const [availableSkills, setAvailableSkills] = useState<SkillItem[]>([]);

  // Active view tab: library or staging
  const [activeTab, setActiveTab] = useState<"library" | "staging">("library");
  const [stagedJobs, setStagedJobs] = useState<ExerciseImportJobItem[]>([]);
  const [isLoadingStagedJobs, setIsLoadingStagedJobs] = useState(false);

  // AI Mass Question Generation modal state
  const [aiBatchModalOpen, setAiBatchModalOpen] = useState(false);
  const [isGeneratingBatch, setIsGeneratingBatch] = useState(false);
  const [batchResult, setBatchResult] = useState<AIBatchQuestionGenerationResponse | null>(null);
  const [copiedJson, setCopiedJson] = useState(false);
  const [subskillsMode, setSubskillsMode] = useState<"all" | "specific">("all");
  const [selectedSubskillIds, setSelectedSubskillIds] = useState<string[]>([]);
  const [batchForm, setBatchForm] = useState<AIBatchQuestionGenerationRequest>({
    skill_id: "",
    generate_for_subskills: false,
    number_of_questions: 5,
    cefr_min_level: "B1",
    cefr_max_level: "B2",
    instructions: "",
    auto_stage: true,
  });

  const loadStagedJobs = async () => {
    setIsLoadingStagedJobs(true);
    try {
      const res = await fetchExerciseImportJobs(1, 20);
      setStagedJobs(res.items || []);
    } catch (err) {
      console.error("Failed to load staged jobs:", err);
    } finally {
      setIsLoadingStagedJobs(false);
    }
  };

  const loadExercises = async () => {
    setIsLoading(true);
    try {
      const data = await fetchExercises({
        q: searchQuery.trim() || undefined,
        domain: categoryFilter || undefined,
        category: categoryFilter || undefined,
        level: levelFilter || undefined,
        status: (statusFilter as any) || undefined,
        skill_id: skillFilter || undefined,
        page,
        page_size: pageSize,
      });
      const items = data.items || [];
      // Clamp: list shrank (bulk action / filter) and current page is now past the end
      if (items.length === 0 && page > 1) {
        setPage(1);
        return;
      }
      setExercises(items);
      setTotal(data.total || 0);
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Failed to load exercises." });
    } finally {
      setIsLoading(false);
    }
  };

  const loadSkills = async () => {
    try {
      const skills = await fetchSkills();
      const active = (skills || []).filter((s) => s.is_active !== false);
      setAvailableSkills(active);
      if (active.length > 0 && !batchForm.skill_id) {
        setBatchForm((prev) => ({ ...prev, skill_id: active[0].id }));
      }
    } catch (err) {
      console.error("Failed to load skills:", err);
    }
  };

  useEffect(() => {
    loadExercises();
  }, [categoryFilter, levelFilter, statusFilter, skillFilter, searchQuery, page, pageSize]);

  // Selection is scoped to the visible page — clear it whenever the page or filters change
  useEffect(() => {
    setSelectedIds(new Set());
  }, [page, pageSize, categoryFilter, levelFilter, statusFilter, skillFilter, searchQuery]);

  useEffect(() => {
    loadSkills();
    loadStagedJobs();
  }, []);

  useEffect(() => {
    const selected = availableSkills.find((s) => s.id === batchForm.skill_id);
    if (selected?.subskills && selected.subskills.length > 0) {
      setSelectedSubskillIds(selected.subskills.map((s) => s.id));
    } else {
      setSelectedSubskillIds([]);
    }
    setSubskillsMode("all");
  }, [batchForm.skill_id, availableSkills]);

  const handleGenerateBatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!batchForm.skill_id) {
      setMsg({ type: "error", text: "Veuillez sélectionner une compétence canonique." });
      return;
    }
    if (batchForm.generate_for_subskills && subskillsMode === "specific" && selectedSubskillIds.length === 0) {
      setMsg({ type: "error", text: "Veuillez sélectionner au moins une sous-compétence cible." });
      return;
    }
    setIsGeneratingBatch(true);
    try {
      const res = await generateExerciseBatch({
        ...batchForm,
        subskill_ids:
          batchForm.generate_for_subskills && subskillsMode === "specific"
            ? selectedSubskillIds
            : undefined,
        instructions: batchForm.instructions?.trim() || undefined,
      });
      setBatchResult(res);
      setMsg({
        type: "success",
        text: `Génération IA terminée : ${res.total_generated} questions créées avec succès !`,
      });
      loadExercises();
      loadStagedJobs();
    } catch (err: any) {
      setMsg({
        type: "error",
        text: err.message || "Échec de la génération par lots avec l'IA.",
      });
    } finally {
      setIsGeneratingBatch(false);
    }
  };

  const handleCopyJson = () => {
    if (!batchResult) return;
    const jsonStr = JSON.stringify(batchResult.import_payload, null, 2);
    navigator.clipboard.writeText(jsonStr);
    setCopiedJson(true);
    setTimeout(() => setCopiedJson(false), 2000);
  };

  const handlePublish = async (id: string, title: string) => {
    try {
      const res = await publishExercise(id);
      setMsg({ type: "success", text: `Published drill "${title}" (v${res.version})!` });
      loadExercises();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Failed to publish exercise." });
    }
  };

  const handleFork = async (id: string, title: string) => {
    try {
      const res = await forkExerciseVersion(id);
      setMsg({ type: "success", text: `Forked "${title}" to draft version v${res.version}.` });
      loadExercises();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Failed to fork exercise." });
    }
  };

  const handleArchive = async (id: string, title: string) => {
    try {
      await archiveExercise(id);
      setMsg({ type: "success", text: `Archivé avec succès : "${title}".` });
      loadExercises();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Failed to archive exercise." });
    }
  };

  // Table/card view toggle
  const [viewMode, setViewMode] = useState<"table" | "cards">(() => {
    const stored = localStorage.getItem("admin-drills-view");
    return stored === "cards" ? "cards" : "table";
  });

  const changeViewMode = (mode: "table" | "cards") => {
    setViewMode(mode);
    localStorage.setItem("admin-drills-view", mode);
    if (mode === "cards") setSelectedIds(new Set());
  };

  const handleSelectAll = () => {
    if (selectedIds.size === exercises.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(exercises.map((ex) => ex.id)));
    }
  };

  const handleToggleSelect = (id: string) => {
    const next = new Set(selectedIds);
    if (next.has(id)) {
      next.delete(id);
    } else {
      next.add(id);
    }
    setSelectedIds(next);
  };

  const handleBulk = async (action: "publish" | "archive" | "fork") => {
    if (selectedIds.size === 0 || isBulkActing) return;
    const targets = exercises.filter((ex) => {
      if (!selectedIds.has(ex.id)) return false;
      if (action === "publish") return ex.status !== "published" && ex.status !== "archived";
      if (action === "archive") return ex.status !== "archived";
      return true;
    });
    if (targets.length === 0) {
      setMsg({ type: "error", text: "Aucun exercice sélectionné n'est éligible pour cette action." });
      return;
    }
    setIsBulkActing(true);
    try {
      const results = await Promise.allSettled(
        targets.map((ex) => {
          if (action === "publish") return publishExercise(ex.id);
          if (action === "archive") return archiveExercise(ex.id);
          return forkExerciseVersion(ex.id);
        }),
      );
      const succeeded = results.filter((r) => r.status === "fulfilled").length;
      const failed = results.length - succeeded;
      const firstError =
        results.find((r): r is PromiseRejectedResult => r.status === "rejected")?.reason?.message || "";
      if (failed > 0) {
        setMsg({
          type: "error",
          text: `Action « ${action} » : ${succeeded} réussi(s), ${failed} échec(s)${firstError ? ` — ${firstError}` : ""}`,
        });
      } else {
        const labels: Record<string, string> = {
          publish: "Publiés",
          archive: "Archivés",
          fork: "Forkés en nouvelle version brouillon",
        };
        setMsg({ type: "success", text: `${labels[action]} : ${succeeded} exercice(s).` });
      }
      setSelectedIds(new Set());
      loadExercises();
    } finally {
      setIsBulkActing(false);
    }
  };

  const totalPages = Math.ceil(total / pageSize) || 1;
  const selectedExercises = exercises.filter((ex) => selectedIds.has(ex.id));
  const publishEligible = selectedExercises.filter(
    (ex) => ex.status !== "published" && ex.status !== "archived",
  ).length;
  const archiveEligible = selectedExercises.filter((ex) => ex.status !== "archived").length;
  const forkEligible = selectedExercises.length;

  const selectedSkill = availableSkills.find((s) => s.id === batchForm.skill_id);
  const pendingJobs = stagedJobs.filter((j) => j.status !== "committed");

  return (
    <AdminLayout>
      <div className="space-y-6 max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border/60 pb-4">
          <div>
            <h1 className="text-2xl font-bold text-foreground flex items-center gap-2">
              <Dumbbell className="h-6 w-6 text-amber-500" />
              Drill Exercises ({total})
            </h1>
            <p className="text-sm text-muted-foreground">
              Gérez et créez des exercices formatifs ciblés pour les compétences TEF.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              asChild
              size="sm"
              variant="outline"
              className="border-border text-foreground hover:bg-muted font-semibold gap-1.5 shadow-2xs"
            >
              <Link to="/admin/exercises/import">
                <Upload className="h-4 w-4" /> Importer un lot
              </Link>
            </Button>
            <Button
              onClick={() => {
                setBatchResult(null);
                setAiBatchModalOpen(true);
              }}
              size="sm"
              variant="outline"
              className="border-primary/40 text-primary hover:bg-primary/10 font-semibold gap-1.5 shadow-2xs"
            >
              <Sparkles className="h-4 w-4 text-primary" /> Génération IA en masse
            </Button>
            <Button
              asChild
              size="sm"
              className="bg-primary hover:bg-primary/90 text-primary-foreground font-semibold gap-1.5 shadow-2xs"
            >
              <Link to="/admin/exercises/new">
                <Plus className="h-4 w-4" /> Créer un exercice
              </Link>
            </Button>
          </div>
        </div>

        {/* Feedback Alert */}
        {msg && (
          <div
            className={`p-3 rounded-lg text-xs flex items-center justify-between ${
              msg.type === "success"
                ? "bg-emerald-500/10 border border-emerald-500/20 text-emerald-700 dark:text-emerald-300"
                : "bg-rose-500/10 border border-rose-500/20 text-rose-700 dark:text-rose-300"
            }`}
          >
            <span className="flex items-center gap-2">
              {msg.type === "success" ? <CheckCircle className="h-4 w-4" /> : <AlertCircle className="h-4 w-4" />}
              {msg.text}
            </span>
            <button onClick={() => setMsg(null)} className="text-muted-foreground hover:text-foreground">
              ✕
            </button>
          </div>
        )}

        {/* Pending Staged Jobs Alert Banner */}
        {pendingJobs.length > 0 && (
          <div className="p-4 rounded-xl border border-primary/30 bg-primary/10 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 shadow-2xs">
            <div className="flex items-start gap-3">
              <div className="p-2 bg-primary/20 text-primary rounded-lg shrink-0 mt-0.5">
                <Upload className="h-5 w-5" />
              </div>
              <div>
                <div className="text-sm font-semibold text-foreground flex items-center gap-2">
                  <span>{pendingJobs.length} lot(s) de questions en staging en attente d'approbation</span>
                  <span className="bg-primary/20 text-primary text-[10px] px-2 py-0.5 rounded font-mono font-bold">Staging Studio</span>
                </div>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Dernier lot : <span className="font-mono text-foreground font-medium">{pendingJobs[0].filename || pendingJobs[0].file_name || pendingJobs[0].id.slice(0, 8)}</span> ({pendingJobs[0].valid_rows} questions prêtes pour examen et commit).
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <Button asChild size="sm" className="bg-primary hover:bg-primary/90 text-primary-foreground font-semibold gap-1.5 shadow-2xs">
                <Link to={`/admin/exercises/import/jobs/${pendingJobs[0].id}`}>
                  <Eye className="h-4 w-4" /> Examiner le lot ({pendingJobs[0].id.slice(0, 8)})
                </Link>
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setActiveTab("staging")}
                className="border-border text-foreground hover:bg-muted font-semibold gap-1.5 shadow-2xs"
              >
                Voir les lots ({stagedJobs.length})
              </Button>
            </div>
          </div>
        )}

        {/* View Tabs */}
        <div className="flex items-center gap-2 border-b border-border/80 pb-0">
          <button
            type="button"
            onClick={() => setActiveTab("library")}
            className={`pb-2.5 px-3 text-sm font-semibold flex items-center gap-2 border-b-2 transition-colors ${
              activeTab === "library"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            <Dumbbell className="h-4 w-4" />
            Bibliothèque d'Exercices ({total})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("staging")}
            className={`pb-2.5 px-3 text-sm font-semibold flex items-center gap-2 border-b-2 transition-colors ${
              activeTab === "staging"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            <Upload className="h-4 w-4" />
            Lots en Staging & Importation ({stagedJobs.length})
            {pendingJobs.length > 0 && (
              <span className="bg-primary/20 text-primary text-[10px] font-mono px-2 py-0.5 rounded-full font-bold">
                {pendingJobs.length} à valider
              </span>
            )}
          </button>
        </div>

        {activeTab === "staging" ? (
          /* Staging Jobs Table View */
          <div className="space-y-4">
            <div className="p-4 rounded-xl border border-border bg-card/60 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 text-xs">
              <div>
                <h3 className="font-semibold text-foreground text-sm flex items-center gap-2">
                  <Upload className="h-4 w-4 text-primary" />
                  Studio de Staging & Pré-validation
                </h3>
                <p className="text-muted-foreground mt-0.5 text-xs">
                  Toutes les questions générées via l'IA ou importées sont isolées dans cette zone de staging.
                  Vous pouvez inspecter chaque question, réviser la taxonomie, détecter les doublons et les approuver pour commit dans la bibliothèque.
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={loadStagedJobs}
                  disabled={isLoadingStagedJobs}
                  className="border-border text-foreground hover:bg-muted text-xs h-8"
                >
                  <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${isLoadingStagedJobs ? "animate-spin" : ""}`} />
                  Actualiser
                </Button>
                <Button asChild size="sm" variant="outline" className="border-border text-foreground hover:bg-muted font-semibold text-xs h-8 gap-1.5">
                  <Link to="/admin/exercises/import">
                    <Upload className="h-3.5 w-3.5" /> Nouvel import / Coller JSON
                  </Link>
                </Button>
              </div>
            </div>

            <UnifiedStagedQuestionsTable onRefreshParent={loadStagedJobs} />
          </div>
        ) : (
          <>
            {/* Filters */}
            <div className="flex flex-wrap items-center gap-3 bg-card border border-border p-3 rounded-xl text-xs">
          <div className="relative min-w-[200px] flex-1 sm:flex-none">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-muted-foreground" />
            <input
              type="text"
              placeholder="Rechercher par titre ou énoncé..."
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setPage(1);
              }}
              className="w-full bg-background border border-border text-foreground rounded pl-8 pr-2.5 py-1.5 focus:ring-1 focus:ring-primary text-xs"
            />
          </div>

          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="bg-background border border-border text-foreground rounded px-2.5 py-1.5 focus:ring-1 focus:ring-primary text-xs"
          >
            <option value="">Tous les statuts</option>
            <option value="draft">Brouillons</option>
            <option value="published">Publiés</option>
            <option value="archived">Archivés</option>
          </select>

          <select
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              setPage(1);
            }}
            className="bg-background border border-border text-foreground rounded px-2.5 py-1.5 focus:ring-1 focus:ring-primary text-xs"
          >
            <option value="">Tous domaines</option>
            <option value="grammar">Grammaire</option>
            <option value="vocabulary">Vocabulaire</option>
            <option value="conjugation">Conjugaison</option>
            <option value="reading">Compréhension écrite</option>
            <option value="listening">Compréhension orale</option>
            <option value="writing">Expression écrite</option>
            <option value="speaking">Expression orale</option>
          </select>

          <select
            value={levelFilter}
            onChange={(e) => {
              setLevelFilter(e.target.value);
              setPage(1);
            }}
            className="bg-background border border-border text-foreground rounded px-2.5 py-1.5 focus:ring-1 focus:ring-primary text-xs"
          >
            <option value="">Tous niveaux</option>
            <option value="A1">A1</option>
            <option value="A2">A2</option>
            <option value="B1">B1</option>
            <option value="B2">B2</option>
            <option value="C1">C1</option>
            <option value="C2">C2</option>
          </select>

          {availableSkills.length > 0 && (
            <select
              value={skillFilter}
              onChange={(e) => {
                setSkillFilter(e.target.value);
                setPage(1);
              }}
              className="bg-background border border-border text-foreground rounded px-2.5 py-1.5 focus:ring-1 focus:ring-primary text-xs max-w-[200px]"
            >
              <option value="">Toutes compétences</option>
              {availableSkills.map((sk) => (
                <option key={sk.id} value={sk.id}>
                  {sk.name}
                </option>
              ))}
            </select>
          )}

          <div className="ml-auto flex items-center gap-0.5 border border-border rounded-lg p-0.5 bg-background">
            <Button
              type="button"
              size="sm"
              variant={viewMode === "table" ? "secondary" : "ghost"}
              onClick={() => changeViewMode("table")}
              className="h-7 w-7 p-0"
              title="Vue tableau"
            >
              <Table2 className="h-3.5 w-3.5" />
            </Button>
            <Button
              type="button"
              size="sm"
              variant={viewMode === "cards" ? "secondary" : "ghost"}
              onClick={() => changeViewMode("cards")}
              className="h-7 w-7 p-0"
              title="Vue cartes"
            >
              <LayoutGrid className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>

        {/* Exercises: table or card grid */}
        {isLoading ? (
          <div className="text-center py-12 text-muted-foreground text-sm">Loading drills...</div>
        ) : exercises.length === 0 ? (
          <div className="text-center py-12 rounded-xl border border-border bg-card text-muted-foreground text-sm">
            No drill exercises found.
          </div>
        ) : viewMode === "table" ? (
          <DrillExercisesTable
            exercises={exercises}
            selectedIds={selectedIds}
            isBusy={isBulkActing}
            onSelectAll={handleSelectAll}
            onToggleSelect={handleToggleSelect}
            onPublish={handlePublish}
            onFork={handleFork}
            onArchive={handleArchive}
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {exercises.map((ex) => (
              <div
                key={ex.id}
                className="rounded-xl border border-border bg-card p-5 space-y-3 hover:border-primary/50 shadow-2xs transition text-card-foreground"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="space-y-1">
                    <h3 className="font-bold text-foreground text-sm">{ex.title}</h3>
                    <div className="flex items-center gap-2 flex-wrap text-2xs">
                      <span className="px-2 py-0.5 rounded bg-muted text-primary uppercase font-medium">
                        {ex.domain || ex.category}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-muted text-foreground font-mono">
                        {ex.level}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-muted text-primary font-mono font-bold border border-border">
                        v{ex.version}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded border uppercase font-bold ${
                          ex.status === "published"
                            ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/20"
                            : ex.status === "archived"
                            ? "bg-slate-500/10 text-slate-700 dark:text-slate-300 border-slate-500/20"
                            : "bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/20"
                        }`}
                      >
                        {ex.status}
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-muted/60 text-muted-foreground font-mono text-[10px]">
                        single_choice
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-1.5 flex-wrap">
                    <Button
                      asChild
                      size="sm"
                      variant="outline"
                      className="h-7 text-xs border-border text-foreground hover:bg-muted gap-1"
                    >
                      <Link to={`/admin/exercises/${ex.id}`}>
                        <Eye className="h-3 w-3 text-blue-500" /> Détails
                      </Link>
                    </Button>
                    <Button
                      asChild
                      size="sm"
                      variant="outline"
                      className="h-7 text-xs border-border text-foreground hover:bg-muted gap-1"
                    >
                      <Link to={`/admin/exercises/${ex.id}/edit`}>
                        <Edit className="h-3 w-3 text-amber-500" /> Modifier
                      </Link>
                    </Button>
                    {ex.status !== "published" && ex.status !== "archived" && (
                      <Button
                        size="sm"
                        onClick={() => handlePublish(ex.id, ex.title)}
                        className="h-7 text-xs bg-emerald-600 hover:bg-emerald-500 text-white font-semibold gap-1"
                      >
                        <CheckCircle className="h-3 w-3" /> Publish
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleFork(ex.id, ex.title)}
                      className="h-7 text-xs border-border text-foreground hover:bg-muted gap-1"
                      title="Fork version"
                    >
                      <GitFork className="h-3 w-3 text-purple-500" /> Fork
                    </Button>
                    {ex.status !== "archived" && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => handleArchive(ex.id, ex.title)}
                        className="h-7 w-7 p-0 text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                        title="Archiver"
                      >
                        <Archive className="h-3 w-3" />
                      </Button>
                    )}
                  </div>
                </div>

                {/* Instructions if present */}
                {ex.instructions && (
                  <div className="text-xs italic text-muted-foreground flex items-center gap-1.5 bg-muted/30 px-2.5 py-1.5 rounded border border-border/60">
                    <Info className="h-3.5 w-3.5 text-primary shrink-0" />
                    <span>{ex.instructions}</span>
                  </div>
                )}

                {/* Stimulus / Document context if present */}
                {ex.passage_text && (
                  <div className="text-xs bg-muted/40 p-2.5 rounded border border-border/80 text-foreground space-y-1">
                    <div className="flex items-center gap-1 text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">
                      <BookOpen className="h-3.5 w-3.5 text-amber-500" />
                      <span>Texte support / Contexte</span>
                    </div>
                    <p className="whitespace-pre-wrap leading-relaxed">{ex.passage_text}</p>
                  </div>
                )}

                <p className="text-xs text-foreground bg-muted/30 p-2.5 rounded border border-border/80 font-medium">
                  {ex.prompt}
                </p>

                {/* Canonical skills tags if loaded */}
                {ex.skills && ex.skills.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-0.5">
                    {ex.skills.map((st, i) => (
                      <span
                        key={i}
                        className="text-[10px] px-2 py-0.5 rounded-full bg-primary/10 text-primary border border-primary/20 font-medium"
                      >
                        {st.skill_name || st.skill_code || st.skill_id}
                        {st.subskill_name ? ` › ${st.subskill_name}` : ""}
                      </span>
                    ))}
                  </div>
                )}

                {/* Options preview */}
                {ex.options_payload && (
                  <div className="flex flex-col gap-1.5 pt-1">
                    {ex.options_payload.map((opt: any, idx: number) => (
                      <div
                        key={idx}
                        className={`text-2xs px-2.5 py-1.5 rounded border ${
                          opt.is_correct
                            ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/20 font-medium"
                            : "bg-muted/40 text-muted-foreground border-border/70"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span>{opt.content || opt.text}</span>
                          {opt.is_correct && <span className="text-[10px] uppercase font-bold text-emerald-600">Correct</span>}
                        </div>
                        {opt.rationale && (
                          <div className="text-[10px] text-muted-foreground mt-0.5 italic">
                            💡 {opt.rationale}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Pagination footer (library tab, table & card views) */}
        {!isLoading && total > 0 && (
          <div className="p-3.5 bg-card border border-border rounded-2xl flex flex-col sm:flex-row items-center justify-between gap-3 text-xs shadow-xs">
            <div className="flex items-center gap-2 text-muted-foreground">
              <span>
                Affichage de {(page - 1) * pageSize + 1} à {Math.min(page * pageSize, total)} sur {total}{" "}
                exercice{total > 1 ? "s" : ""}
              </span>
              <span>•</span>
              <select
                value={pageSize}
                onChange={(e) => {
                  setPageSize(parseInt(e.target.value, 10));
                  setPage(1);
                }}
                className="rounded border border-border bg-background p-1 text-2xs text-foreground"
              >
                <option value="25">25 par page</option>
                <option value="50">50 par page</option>
                <option value="100">100 par page</option>
              </select>
            </div>

            <div className="flex items-center gap-1.5">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setPage((p) => Math.max(p - 1, 1))}
                disabled={page <= 1}
                className="h-7 text-xs gap-1"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Précédent
              </Button>
              <span className="px-2 font-mono text-2xs text-muted-foreground">
                Page {page} / {totalPages}
              </span>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setPage((p) => Math.min(p + 1, totalPages))}
                disabled={page >= totalPages}
                className="h-7 text-xs gap-1"
              >
                Suivant <ChevronRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
        )}
          </>
        )}

        {/* Multi-select bulk actions dock (table view) */}
        {activeTab === "library" && viewMode === "table" && (
          <BulkActionsDock
            count={selectedIds.size}
            publishEligible={publishEligible}
            archiveEligible={archiveEligible}
            forkEligible={forkEligible}
            isBusy={isBulkActing}
            onPublish={() => handleBulk("publish")}
            onArchive={() => handleBulk("archive")}
            onFork={() => handleBulk("fork")}
            onClear={() => setSelectedIds(new Set())}
          />
        )}

        {/* Modal: AI Mass Question Generation */}
        {aiBatchModalOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-background/80 backdrop-blur-xs p-4">
            <div className="w-full max-w-3xl rounded-xl border border-border bg-card p-6 space-y-4 shadow-2xl max-h-[90vh] overflow-y-auto text-card-foreground">
              <div className="flex items-center justify-between border-b border-border/80 pb-3">
                <div className="flex items-center gap-2">
                  <div className="p-1.5 bg-primary/10 rounded-lg text-primary">
                    <Sparkles className="h-5 w-5" />
                  </div>
                  <div>
                    <h2 className="text-base font-bold text-foreground">Génération IA de questions en masse</h2>
                    <p className="text-xs text-muted-foreground">Création par lots TEF Canada propulsée par Gemini</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setAiBatchModalOpen(false);
                    setBatchResult(null);
                  }}
                  disabled={isGeneratingBatch}
                  className="text-muted-foreground hover:text-foreground text-sm"
                >
                  ✕
                </button>
              </div>

              {!batchResult ? (
                <form onSubmit={handleGenerateBatch} className="space-y-4 text-xs">
                  <div className="p-3 rounded-lg bg-primary/5 border border-primary/20 text-xs flex items-start gap-2 text-foreground">
                    <Info className="h-4 w-4 shrink-0 mt-0.5 text-primary" />
                    <span>
                      Générez jusqu'à 20 questions à choix unique alignées sur le format officiel TEF Canada avec distracteurs justifiés pédagogiquement.
                    </span>
                  </div>

                  {/* Canonical Skill Selection */}
                  <div>
                    <label htmlFor="batch_skill_id" className="block text-foreground mb-1 font-medium">
                      Compétence Canonique <span className="text-rose-500">*</span>
                    </label>
                    <select
                      id="batch_skill_id"
                      required
                      value={batchForm.skill_id}
                      onChange={(e) => setBatchForm({ ...batchForm, skill_id: e.target.value })}
                      className="w-full rounded-md border border-border bg-background p-2 text-foreground focus:ring-1 focus:ring-primary"
                    >
                      <option value="">Sélectionner une compétence canonique...</option>
                      {availableSkills.map((sk) => (
                        <option key={sk.id} value={sk.id}>
                          {sk.name} ({sk.code}) — {sk.domain || sk.category}
                        </option>
                      ))}
                    </select>
                  </div>

                  {/* Selected Skill Domain / Category Info Badge */}
                  {selectedSkill && (
                    <div className="p-2.5 rounded-md border border-border bg-muted/40 flex items-center justify-between text-xs">
                      <div className="flex items-center gap-2">
                        <span className="text-muted-foreground">Domaine :</span>
                        <span className="font-semibold text-foreground capitalize">
                          {selectedSkill.domain || selectedSkill.category}
                        </span>
                        <span className="text-muted-foreground">|</span>
                        <span className="font-mono text-[11px] text-muted-foreground">{selectedSkill.code}</span>
                      </div>
                      <span className="text-[11px] text-primary font-medium">
                        {selectedSkill.subskills?.length
                          ? `${selectedSkill.subskills.length} sous-compétence(s) disponible(s)`
                          : "Compétence indivisible"}
                      </span>
                    </div>
                  )}

                  {/* Subskills toggle & specific selection */}
                  <div className="space-y-3 p-3 rounded-md border border-border bg-card">
                    <div className="flex items-start gap-2.5">
                      <input
                        id="batch_generate_for_subskills"
                        type="checkbox"
                        checked={batchForm.generate_for_subskills}
                        onChange={(e) =>
                          setBatchForm({ ...batchForm, generate_for_subskills: e.target.checked })
                        }
                        className="mt-0.5 rounded border-border text-primary focus:ring-primary"
                      />
                      <div>
                        <label
                          htmlFor="batch_generate_for_subskills"
                          className="font-medium text-foreground cursor-pointer block"
                        >
                          Équilibrer la génération sur les sous-compétences
                        </label>
                        <p className="text-[11px] text-muted-foreground">
                          Distribue équitablement les questions générées à travers les sous-compétences canoniques enregistrées.
                        </p>
                      </div>
                    </div>

                    {batchForm.generate_for_subskills && selectedSkill?.subskills && selectedSkill.subskills.length > 0 && (
                      <div className="pl-6 pt-2 border-t border-border/60 space-y-2.5">
                        <div className="flex flex-wrap items-center gap-4 text-xs">
                          <label className="flex items-center gap-1.5 cursor-pointer font-medium text-foreground">
                            <input
                              type="radio"
                              name="subskills_mode"
                              value="all"
                              checked={subskillsMode === "all"}
                              onChange={() => setSubskillsMode("all")}
                              className="text-primary focus:ring-primary"
                            />
                            <span>Toutes les sous-compétences ({selectedSkill.subskills.length})</span>
                          </label>
                          <label className="flex items-center gap-1.5 cursor-pointer font-medium text-foreground">
                            <input
                              type="radio"
                              name="subskills_mode"
                              value="specific"
                              checked={subskillsMode === "specific"}
                              onChange={() => setSubskillsMode("specific")}
                              className="text-primary focus:ring-primary"
                            />
                            <span>Sélectionner des sous-compétences spécifiques</span>
                          </label>
                        </div>

                        {subskillsMode === "specific" && (
                          <div className="p-2.5 rounded border border-border/80 bg-muted/30 space-y-2">
                            <div className="flex items-center justify-between text-[11px]">
                              <span className="text-muted-foreground">
                                {selectedSubskillIds.length} sur {selectedSkill.subskills?.length || 0} sous-compétence(s) sélectionnée(s)
                              </span>
                              <div className="flex items-center gap-2">
                                <button
                                  type="button"
                                  onClick={() => setSelectedSubskillIds((selectedSkill.subskills || []).map((s) => s.id))}
                                  className="text-primary hover:underline font-medium text-[11px]"
                                >
                                  Tout sélectionner
                                </button>
                                <span className="text-muted-foreground">|</span>
                                <button
                                  type="button"
                                  onClick={() => setSelectedSubskillIds([])}
                                  className="text-muted-foreground hover:underline text-[11px]"
                                >
                                  Tout désélectionner
                                </button>
                              </div>
                            </div>

                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 max-h-[160px] overflow-y-auto pr-1">
                              {(selectedSkill.subskills || []).map((sub) => {
                                const isChecked = selectedSubskillIds.includes(sub.id);
                                return (
                                  <label
                                    key={sub.id}
                                    className={`flex items-start gap-2 p-1.5 rounded border text-xs cursor-pointer transition-colors ${
                                      isChecked
                                        ? "bg-primary/10 border-primary/30 text-foreground font-medium"
                                        : "bg-background border-border/70 text-muted-foreground hover:border-border"
                                    }`}
                                  >
                                    <input
                                      type="checkbox"
                                      checked={isChecked}
                                      onChange={(e) => {
                                        if (e.target.checked) {
                                          setSelectedSubskillIds([...selectedSubskillIds, sub.id]);
                                        } else {
                                          setSelectedSubskillIds(selectedSubskillIds.filter((id) => id !== sub.id));
                                        }
                                      }}
                                      className="mt-0.5 rounded border-border text-primary focus:ring-primary"
                                    />
                                    <div className="min-w-0">
                                      <span className="block truncate">{sub.name}</span>
                                      <span className="font-mono text-[10px] text-muted-foreground">{sub.code}</span>
                                    </div>
                                  </label>
                                );
                              })}
                            </div>

                            {selectedSubskillIds.length === 0 && (
                              <p className="text-[11px] text-rose-500 font-medium">
                                ⚠️ Veuillez sélectionner au moins une sous-compétence.
                              </p>
                            )}
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  {/* CEFR Progression Range */}
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label htmlFor="batch_cefr_min" className="block text-foreground mb-1 font-medium">
                        Niveau CECRL Minimum
                      </label>
                      <select
                        id="batch_cefr_min"
                        value={batchForm.cefr_min_level}
                        onChange={(e) => setBatchForm({ ...batchForm, cefr_min_level: e.target.value })}
                        className="w-full rounded-md border border-border bg-background p-2 text-foreground focus:ring-1 focus:ring-primary"
                      >
                        <option value="A1">A1</option>
                        <option value="A2">A2</option>
                        <option value="B1">B1</option>
                        <option value="B2">B2</option>
                        <option value="C1">C1</option>
                        <option value="C2">C2</option>
                      </select>
                    </div>

                    <div>
                      <label htmlFor="batch_cefr_max" className="block text-foreground mb-1 font-medium">
                        Niveau CECRL Maximum
                      </label>
                      <select
                        id="batch_cefr_max"
                        value={batchForm.cefr_max_level}
                        onChange={(e) => setBatchForm({ ...batchForm, cefr_max_level: e.target.value })}
                        className="w-full rounded-md border border-border bg-background p-2 text-foreground focus:ring-1 focus:ring-primary"
                      >
                        <option value="A1">A1</option>
                        <option value="A2">A2</option>
                        <option value="B1">B1</option>
                        <option value="B2">B2</option>
                        <option value="C1">C1</option>
                        <option value="C2">C2</option>
                      </select>
                    </div>
                  </div>

                  {/* Number of Questions & Format */}
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label htmlFor="batch_count" className="block text-foreground mb-1 font-medium">
                        Nombre de questions (1 à 20)
                      </label>
                      <input
                        id="batch_count"
                        type="number"
                        min={1}
                        max={20}
                        value={batchForm.number_of_questions}
                        onChange={(e) =>
                          setBatchForm({
                            ...batchForm,
                            number_of_questions: Math.max(1, Math.min(20, parseInt(e.target.value, 10) || 1)),
                          })
                        }
                        className="w-full rounded-md border border-border bg-background p-2 text-foreground focus:ring-1 focus:ring-primary"
                      />
                    </div>

                    <div>
                      <label className="block text-foreground mb-1 font-medium">Format imposé</label>
                      <div className="flex items-center gap-2 p-2 rounded-md border border-border bg-muted/40 text-muted-foreground h-[38px]">
                        <Radio className="h-4 w-4 text-primary" />
                        <span className="font-semibold text-foreground text-xs">single_choice (4 options)</span>
                      </div>
                    </div>
                  </div>

                  {/* Pedagogical Instructions / Context */}
                  <div>
                    <label htmlFor="batch_instructions" className="block text-foreground mb-1 font-medium">
                      Consignes et contexte pédagogiques (optionnel)
                    </label>
                    <textarea
                      id="batch_instructions"
                      rows={2}
                      placeholder="e.g. Ciblez des contextes professionnels québécois, inclure des pièges sur les accords du participe passé..."
                      value={batchForm.instructions || ""}
                      onChange={(e) => setBatchForm({ ...batchForm, instructions: e.target.value })}
                      className="w-full rounded-md border border-border bg-background p-2 text-foreground focus:ring-1 focus:ring-primary"
                    />
                  </div>

                  {/* Auto-stage toggle */}
                  <div className="flex items-start gap-2.5 p-3 rounded-md border border-primary/20 bg-primary/5">
                    <input
                      id="batch_auto_stage"
                      type="checkbox"
                      checked={batchForm.auto_stage}
                      onChange={(e) => setBatchForm({ ...batchForm, auto_stage: e.target.checked })}
                      className="mt-0.5 rounded border-border text-primary focus:ring-primary"
                    />
                    <div>
                      <label
                        htmlFor="batch_auto_stage"
                        className="font-medium text-foreground cursor-pointer block"
                      >
                        Intégrer automatiquement dans le Studio d'importation (recommandé)
                      </label>
                      <p className="text-[11px] text-muted-foreground">
                        Crée un lot d'importation isolé avec validation de schéma, détection de doublons et revue humaine avant publication.
                      </p>
                    </div>
                  </div>

                  <div className="flex justify-end gap-2 pt-3 border-t border-border/80">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={isGeneratingBatch}
                      onClick={() => setAiBatchModalOpen(false)}
                      className="border-border text-foreground hover:bg-muted"
                    >
                      Annuler
                    </Button>
                    <Button
                      type="submit"
                      size="sm"
                      disabled={
                        isGeneratingBatch ||
                        !batchForm.skill_id ||
                        (batchForm.generate_for_subskills && subskillsMode === "specific" && selectedSubskillIds.length === 0)
                      }
                      className="bg-primary hover:bg-primary/90 text-primary-foreground font-semibold gap-1.5"
                    >
                      {isGeneratingBatch ? (
                        <>
                          <Loader2 className="h-4 w-4 animate-spin" /> Génération par Gemini en cours...
                        </>
                      ) : (
                        <>
                          <Sparkles className="h-4 w-4" /> Générer les questions
                        </>
                      )}
                    </Button>
                  </div>
                </form>
              ) : (
                <div className="space-y-4 text-xs">
                  {/* Summary Banner */}
                  <div className="p-4 rounded-lg bg-emerald-500/10 border border-emerald-500/30 space-y-2">
                    <div className="flex items-center gap-2 font-bold text-emerald-700 dark:text-emerald-300 text-sm">
                      <CheckCircle className="h-5 w-5" />
                      <span>
                        Génération réussie : {batchResult.total_generated} questions créées
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground pt-1">
                      <span className="bg-background/80 px-2 py-0.5 rounded border border-border">
                        Modèle: {batchResult.metadata?.model || "gemini-3.8-flash"}
                      </span>
                      <span className="bg-background/80 px-2 py-0.5 rounded border border-border">
                        Latence: {batchResult.metadata?.latency_ms}ms
                      </span>
                      {batchResult.metadata?.is_simulation && (
                        <span className="bg-amber-500/20 text-amber-700 dark:text-amber-300 px-2 py-0.5 rounded border border-amber-500/30 font-medium">
                          Mode simulation déterministe
                        </span>
                      )}
                    </div>
                  </div>

                  {/* 1-Click Link to Staged Job */}
                  {batchResult.staged_job_id && (
                    <div className="p-4 rounded-lg border border-primary/30 bg-primary/10 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                      <div>
                        <div className="font-semibold text-primary text-sm flex items-center gap-1.5">
                          <Upload className="h-4 w-4" /> Lot pré-enregistré dans le Studio
                        </div>
                        <p className="text-muted-foreground text-[11px] mt-0.5">
                          Toutes les questions ont été placées dans la table de staging pour vérification et détection de doublons.
                        </p>
                      </div>
                      <Button asChild size="sm" className="bg-primary hover:bg-primary/90 text-primary-foreground font-semibold shrink-0 gap-1.5">
                        <Link to={`/admin/exercises/import/jobs/${batchResult.staged_job_id}`}>
                          Inspecter le lot ({batchResult.staged_job_id.slice(0, 8)}...)
                        </Link>
                      </Button>
                    </div>
                  )}

                  {/* Questions Preview List */}
                  <div>
                    <div className="font-semibold text-foreground mb-2 flex items-center justify-between">
                      <span>Aperçu des questions générées ({batchResult.import_payload?.exercises?.length || 0})</span>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={handleCopyJson}
                        className="text-muted-foreground hover:text-foreground gap-1 text-[11px] h-7 px-2"
                      >
                        {copiedJson ? (
                          <>
                            <Check className="h-3.5 w-3.5 text-emerald-500" /> Copié !
                          </>
                        ) : (
                          <>
                            <Copy className="h-3.5 w-3.5" /> Copier le JSON brut
                          </>
                        )}
                      </Button>
                    </div>
                    <div className="space-y-4 max-h-[520px] overflow-y-auto pr-1">
                      {(batchResult.import_payload?.exercises || []).map((ex: any, idx: number) => {
                        const rawOptions = ex.options || ex.options_payload || [];
                        const formattedOptions = rawOptions.map((opt: any) => ({
                          content: opt.content || opt.text || "",
                          is_correct: !!opt.is_correct,
                          rationale: opt.distractor_rationale || opt.rationale || null,
                        }));
                        return (
                          <div key={idx} className="space-y-1">
                            <div className="text-[11px] font-semibold text-muted-foreground flex items-center justify-between px-1">
                              <span className="flex items-center gap-1.5 font-bold text-foreground">
                                Question #{idx + 1}
                              </span>
                              {ex.taxonomy?.subskill && (
                                <span className="font-mono text-primary bg-primary/10 px-2 py-0.5 rounded text-[10px] border border-primary/20">
                                  Sous-compétence : {ex.taxonomy.subskill}
                                </span>
                              )}
                            </div>
                            <ExercisePreviewCard
                              title={ex.title}
                              prompt={ex.prompt}
                              category={ex.category}
                              level={ex.level}
                              difficulty={ex.difficulty}
                              points={ex.points || 1}
                              instructions={ex.instructions}
                              passage_text={ex.passage_text}
                              explanation={ex.explanation}
                              options={formattedOptions}
                              subskill={ex.taxonomy?.subskill}
                              showAdminSolution={true}
                            />
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  {/* Actions Footer */}
                  <div className="flex items-center justify-between pt-3 border-t border-border/80">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setBatchResult(null)}
                      className="border-border text-foreground hover:bg-muted"
                    >
                      Nouvelle génération
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      onClick={() => {
                        setAiBatchModalOpen(false);
                        setBatchResult(null);
                      }}
                      className="bg-secondary text-secondary-foreground hover:bg-secondary/80 font-medium"
                    >
                      Fermer
                    </Button>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </AdminLayout>
  );
};
