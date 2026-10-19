import React, { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { AdminLayout } from "../AdminLayout";
import {
  fetchExercise,
  publishExercise,
  forkExerciseVersion,
  archiveExercise,
  fetchExerciseAuditLogs,
} from "../api";
import type { ExerciseItem, AuditLogItem } from "../types";
import { ExerciseStatusBadge } from "./components/ExerciseStatusBadge";
import { ExercisePreviewCard } from "./components/ExercisePreviewCard";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import {
  ArrowLeft,
  Edit,
  GitFork,
  Send,
  Archive,
  Clock,
  History,
  Loader2,
  CheckCircle,
  AlertCircle,
  Tag,
} from "lucide-react";

export const ExerciseDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();

  const [exercise, setExercise] = useState<ExerciseItem | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [activeTab, setActiveTab] = useState("preview");
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [msg, setMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const loadData = async () => {
    if (!id) return;
    setLoading(true);
    try {
      const [exData, logs] = await Promise.all([
        fetchExercise(id),
        fetchExerciseAuditLogs(id).catch(() => ({ items: [], total: 0 })),
      ]);
      setExercise(exData);
      const auditItems = Array.isArray(logs) ? logs : ((logs as any)?.items || []);
      setAuditLogs(auditItems);
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Impossible de charger les détails de l'exercice." });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [id]);

  const handlePublish = async () => {
    if (!id) return;
    setActionLoading(true);
    try {
      await publishExercise(id);
      setMsg({ type: "success", text: "Exercice publié avec succès." });
      await loadData();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de la publication." });
    } finally {
      setActionLoading(false);
    }
  };

  const handleFork = async () => {
    if (!id) return;
    setActionLoading(true);
    try {
      const result = await forkExerciseVersion(id);
      setMsg({ type: "success", text: `Nouvelle version v${result.version} créée en brouillon.` });
      await loadData();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec du fork de l'exercice." });
    } finally {
      setActionLoading(false);
    }
  };

  const handleArchive = async () => {
    if (!id) return;
    if (!window.confirm("Êtes-vous sûr de vouloir archiver cet exercice ?")) return;
    setActionLoading(true);
    try {
      await archiveExercise(id);
      setMsg({ type: "success", text: "Exercice archivé." });
      await loadData();
    } catch (err: any) {
      setMsg({ type: "error", text: err.message || "Échec de l'archivage." });
    } finally {
      setActionLoading(false);
    }
  };

  if (loading) {
    return (
      <AdminLayout headerTitle="Détails de l'Exercice">
        <div className="flex flex-col items-center justify-center min-h-[300px]">
          <Loader2 className="w-8 h-8 animate-spin text-primary mb-2" />
          <p className="text-sm text-muted-foreground">Chargement des données...</p>
        </div>
      </AdminLayout>
    );
  }

  if (!exercise) {
    return (
      <AdminLayout headerTitle="Exercice non trouvé">
        <div className="text-center py-12 space-y-4">
          <p className="text-muted-foreground">L'exercice demandé n'existe pas ou a été supprimé.</p>
          <Button asChild variant="outline">
            <Link to="/admin/exercises">
              <ArrowLeft className="w-4 h-4 mr-2" /> Retour à la bibliothèque
            </Link>
          </Button>
        </div>
      </AdminLayout>
    );
  }

  const isPublished = exercise.status === "published" || !!exercise.is_published;
  const isArchived = exercise.status === "archived";

  return (
    <AdminLayout
      headerTitle={exercise.title || `Exercice ${exercise.id.slice(0, 8)}`}
      headerActions={
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" asChild>
            <Link to="/admin/exercises">
              <ArrowLeft className="w-4 h-4 mr-1.5" />
              Bibliothèque
            </Link>
          </Button>
          <Button variant="outline" size="sm" asChild>
            <Link to={`/admin/exercises/${exercise.id}/edit`}>
              <Edit className="w-4 h-4 mr-1.5" />
              Modifier
            </Link>
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={actionLoading}
            onClick={handleFork}
          >
            <GitFork className="w-4 h-4 mr-1.5" />
            Dupliquer / Versionner
          </Button>
          {!isPublished && !isArchived && (
            <Button
              size="sm"
              disabled={actionLoading}
              onClick={handlePublish}
              className="bg-emerald-600 hover:bg-emerald-700 text-white"
            >
              <Send className="w-4 h-4 mr-1.5" />
              Publier
            </Button>
          )}
          {!isArchived && (
            <Button
              variant="ghost"
              size="sm"
              disabled={actionLoading}
              onClick={handleArchive}
              className="text-destructive hover:bg-destructive/10"
            >
              <Archive className="w-4 h-4 mr-1.5" />
              Archiver
            </Button>
          )}
        </div>
      }
    >
      {msg && (
        <div
          className={`p-3 rounded-md flex items-center gap-2 text-sm border ${
            msg.type === "success"
              ? "bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/30 dark:text-emerald-300 dark:border-emerald-800"
              : "bg-destructive/10 text-destructive border-destructive/20"
          }`}
        >
          {msg.type === "success" ? (
            <CheckCircle className="w-4 h-4 shrink-0" />
          ) : (
            <AlertCircle className="w-4 h-4 shrink-0" />
          )}
          <span>{msg.text}</span>
        </div>
      )}

      {/* Top Metadata Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Statut</span>
          <div className="mt-1">
            <ExerciseStatusBadge status={exercise.status} is_published={exercise.is_published} />
          </div>
        </Card>
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Version</span>
          <div className="mt-1 font-semibold text-sm">v{exercise.version || 1}</div>
        </Card>
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Niveau CECR</span>
          <div className="mt-1">
            <Badge variant="outline" className="font-semibold text-xs">{exercise.level}</Badge>
          </div>
        </Card>
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Domaine</span>
          <div className="mt-1 font-semibold text-sm capitalize">{exercise.domain || exercise.category}</div>
        </Card>
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Difficulté</span>
          <div className="mt-1 font-semibold text-sm">{exercise.difficulty || 3}/5</div>
        </Card>
        <Card className="p-3">
          <span className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider block">Points</span>
          <div className="mt-1 font-semibold text-sm">{exercise.points || 5} pts</div>
        </Card>
      </div>

      {/* Main Content Tabs */}
      <Tabs value={activeTab} onValueChange={setActiveTab} className="space-y-4">
        <TabsList className="border-b w-full justify-start rounded-none h-auto p-0 bg-transparent gap-4">
          <TabsTrigger
            value="preview"
            className="rounded-none border-b-2 border-transparent data-[state=active]:border-primary data-[state=active]:bg-transparent pb-2 px-1 text-sm font-medium"
          >
            Aperçu Pédagogique
          </TabsTrigger>
          <TabsTrigger
            value="taxonomy"
            className="rounded-none border-b-2 border-transparent data-[state=active]:border-primary data-[state=active]:bg-transparent pb-2 px-1 text-sm font-medium"
          >
            Taxonomie & Compétences ({exercise.skills?.length || 0})
          </TabsTrigger>
          <TabsTrigger
            value="audit"
            className="rounded-none border-b-2 border-transparent data-[state=active]:border-primary data-[state=active]:bg-transparent pb-2 px-1 text-sm font-medium"
          >
            Journal d'Audit ({auditLogs.length})
          </TabsTrigger>
        </TabsList>

        {/* Tab 1: Pedagogical Preview */}
        <TabsContent value="preview" className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-8">
              <ExercisePreviewCard
                title={exercise.title}
                prompt={exercise.prompt}
                category={exercise.domain || exercise.category}
                level={exercise.level}
                difficulty={exercise.difficulty}
                points={exercise.points}
                instructions={exercise.instructions || undefined}
                passage_text={exercise.passage_text}
                explanation={exercise.explanation}
                options={
                  (exercise.options_payload || []).map((opt: any) => ({
                    content: opt.content || opt.text || "",
                    is_correct: !!opt.is_correct,
                    rationale: opt.rationale || "",
                  }))
                }
                showAdminSolution={true}
              />
            </div>

            <div className="lg:col-span-4 space-y-4">
              <Card>
                <CardHeader className="pb-3 border-b">
                  <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    Format & Contraintes
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3 pt-3 text-xs">
                  <div>
                    <span className="text-muted-foreground block">Format d'évaluation :</span>
                    <span className="font-mono font-medium text-foreground">Choix unique (single_choice)</span>
                  </div>
                  <div>
                    <span className="text-muted-foreground block">Nombre d'options :</span>
                    <span className="font-medium text-foreground">{exercise.options_payload?.length || 0} options</span>
                  </div>
                  {exercise.media_url && (
                    <div>
                      <span className="text-muted-foreground block">Ressource Audio/Média :</span>
                      <a
                        href={exercise.media_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-primary hover:underline break-all"
                      >
                        {exercise.media_url}
                      </a>
                    </div>
                  )}
                  <div className="pt-2 border-t">
                    <span className="text-muted-foreground block">Identifiant unique :</span>
                    <span className="font-mono text-[11px] text-muted-foreground select-all">{exercise.id}</span>
                  </div>
                </CardContent>
              </Card>
            </div>
          </div>
        </TabsContent>

        {/* Tab 2: Taxonomy */}
        <TabsContent value="taxonomy" className="space-y-4">
          <Card>
            <CardHeader className="pb-3 border-b">
              <CardTitle className="text-sm font-semibold flex items-center gap-2">
                <Tag className="w-4 h-4 text-primary" />
                Compétences et Alignements Taxonomiques
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-4">
              {!exercise.skills || exercise.skills.length === 0 ? (
                <div className="text-center py-6 text-sm text-muted-foreground italic">
                  Aucune compétence explicitement associée à cet exercice.
                </div>
              ) : (
                <div className="divide-y border rounded-md">
                  {exercise.skills.map((st, idx) => (
                    <div key={idx} className="p-3 flex items-center justify-between text-sm">
                      <div className="space-y-0.5">
                        <div className="flex items-center gap-2">
                          <Badge
                            variant={st.role === "primary" ? "default" : "secondary"}
                            className="text-xs"
                          >
                            {st.role === "primary" ? "Principale" : "Secondaire"}
                          </Badge>
                          <span className="font-semibold text-foreground">
                            {st.skill_name || st.skill_code || st.skill_id}
                          </span>
                          {st.skill_code && (
                            <span className="font-mono text-xs text-muted-foreground">({st.skill_code})</span>
                          )}
                        </div>
                        {st.subskill_name && (
                          <div className="text-xs text-muted-foreground pl-1.5 border-l-2 border-primary/30 mt-1">
                            Sous-compétence : <span className="font-medium">{st.subskill_name}</span>
                          </div>
                        )}
                      </div>
                      <div className="text-xs text-muted-foreground font-mono">
                        Poids : {st.weight ?? 1.0}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Tab 3: Audit Trail */}
        <TabsContent value="audit" className="space-y-4">
          <Card>
            <CardHeader className="pb-3 border-b">
              <CardTitle className="text-sm font-semibold flex items-center gap-2">
                <History className="w-4 h-4 text-primary" />
                Historique des Actions et Audit
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-4">
              {auditLogs.length === 0 ? (
                <div className="text-center py-6 text-sm text-muted-foreground italic">
                  Aucun événement d'audit enregistré pour cet exercice.
                </div>
              ) : (
                <div className="space-y-3">
                  {auditLogs.map((log) => (
                    <div
                      key={log.id}
                      className="p-3 rounded-lg border bg-muted/20 flex items-start justify-between gap-4 text-xs"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <Badge variant="outline" className="font-mono text-[10px] uppercase">
                            {log.action}
                          </Badge>
                          <span className="font-medium text-foreground">{log.payload?.description || log.action}</span>
                        </div>
                        <div className="text-muted-foreground text-[11px]">
                          Par : {log.actor_email || log.actor_user_id || "Système"}
                        </div>
                      </div>
                      <div className="shrink-0 text-muted-foreground flex items-center gap-1 text-[11px]">
                        <Clock className="w-3 h-3" />
                        {new Date(log.created_at).toLocaleString("fr-FR")}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </AdminLayout>
  );
};
