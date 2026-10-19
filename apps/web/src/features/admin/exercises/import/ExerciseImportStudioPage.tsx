import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AdminLayout } from "../../AdminLayout";
import {
  fetchExerciseImportJobs,
  uploadExerciseImportFile,
  pasteExerciseImportJson,
  deleteExerciseImportJob,
} from "../../api";
import type { ExerciseImportJobItem } from "../../types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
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
import { UnifiedStagedQuestionsTable } from "./UnifiedStagedQuestionsTable";
import {
  Upload,
  FileText,
  FileSpreadsheet,
  ArrowLeft,
  CheckCircle,
  AlertCircle,
  Loader2,
  Eye,
  RefreshCw,
  Code2,
  Sparkles,
  ClipboardPaste,
  Trash2,
} from "lucide-react";

const SAMPLE_IMPORT_JSON = JSON.stringify(
  {
    schema_version: "tef.exercise.import.v1",
    metadata: {
      source: "coller_json",
      description: "Exercices formatifs B2",
    },
    exercises: [
      {
        external_id: "drill-sample-01",
        title: "Subjonctif après 'Bien que'",
        category: "grammar",
        level: "B2",
        difficulty: 3,
        prompt: "Bien qu'il ___ (faire) froid, les enfants jouent dehors.",
        passage_text: "Météo hivernale au Québec.",
        instructions: "Choisissez la bonne forme verbale.",
        explanation: "'Bien que' exige le subjonctif présent.",
        points: 5,
        options: [
          {
            id: "opt-1",
            content: "fasse",
            is_correct: true,
            distractor_rationale: "Subjonctif présent requis après 'bien que'.",
          },
          {
            id: "opt-2",
            content: "fait",
            is_correct: false,
            distractor_rationale: "Indicatif présent erroné.",
          },
          {
            id: "opt-3",
            content: "fera",
            is_correct: false,
            distractor_rationale: "Futur simple erroné.",
          },
        ],
        taxonomy: {
          primary_skill: "grammar_subjonctif",
        },
      },
    ],
  },
  null,
  2
);

export const ExerciseImportStudioPage: React.FC = () => {
  const navigate = useNavigate();
  const [jobs, setJobs] = useState<ExerciseImportJobItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [importMode, setImportMode] = useState<"upload" | "paste">("upload");

  // File Upload State
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  // Paste JSON State
  const [jsonText, setJsonText] = useState("");
  const [pasteFilename, setPasteFilename] = useState("exercices_colles.json");
  const [jsonSyntaxError, setJsonSyntaxError] = useState<string | null>(null);

  // Notification State
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Lot Deletion State
  const [jobToDelete, setJobToDelete] = useState<ExerciseImportJobItem | null>(null);
  const [deleteJobModalOpen, setDeleteJobModalOpen] = useState(false);
  const [isDeletingJob, setIsDeletingJob] = useState(false);
  const [refreshTrigger, setRefreshTrigger] = useState(0);

  const handleConfirmDeleteJob = async () => {
    if (!jobToDelete) return;
    setIsDeletingJob(true);
    try {
      const res = await deleteExerciseImportJob(jobToDelete.id);
      setSuccessMsg(
        `Lot "${jobToDelete.filename || jobToDelete.id}" et ses ${res.deleted_rows_count} question(s) ont été supprimés avec succès.`
      );
      setDeleteJobModalOpen(false);
      setJobToDelete(null);
      await loadJobs();
      setRefreshTrigger((prev) => prev + 1);
    } catch (err: any) {
      setErrorMsg(err.message || "Échec de la suppression du lot.");
    } finally {
      setIsDeletingJob(false);
    }
  };

  const loadJobs = async () => {
    setLoading(true);
    try {
      const res = await fetchExerciseImportJobs();
      setJobs(res.items || []);
    } catch (err: any) {
      setErrorMsg(err.message || "Impossible de charger la liste des imports.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadJobs();
  }, []);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const ext = file.name.split(".").pop()?.toLowerCase();
    if (ext !== "json" && ext !== "csv") {
      setErrorMsg("Format de fichier non pris en charge. Veuillez choisir un fichier .json ou .csv.");
      setSelectedFile(null);
      return;
    }

    if (file.size > 10 * 1024 * 1024) {
      setErrorMsg("Le fichier dépasse la taille maximale autorisée de 10 Mo.");
      setSelectedFile(null);
      return;
    }

    setErrorMsg(null);
    setSelectedFile(file);
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      setErrorMsg("Veuillez sélectionner un fichier JSON ou CSV à téléverser.");
      return;
    }

    setUploading(true);
    setErrorMsg(null);
    setSuccessMsg(null);

    try {
      const job = await uploadExerciseImportFile(selectedFile);
      setSuccessMsg(`Fichier ${selectedFile.name} téléversé avec succès. Redirection vers le lot...`);
      setTimeout(() => {
        navigate(`/admin/exercises/import/jobs/${job.id}`);
      }, 1000);
    } catch (err: any) {
      setErrorMsg(err.message || "Échec du téléversement et de l'analyse du fichier.");
    } finally {
      setUploading(false);
    }
  };

  const handleJsonTextChange = (text: string) => {
    setJsonText(text);
    if (!text.trim()) {
      setJsonSyntaxError(null);
      return;
    }
    try {
      JSON.parse(text);
      setJsonSyntaxError(null);
    } catch (err: any) {
      setJsonSyntaxError(err.message || "JSON syntaxiquement invalide.");
    }
  };

  const handleFormatJson = () => {
    try {
      const parsed = JSON.parse(jsonText);
      setJsonText(JSON.stringify(parsed, null, 2));
      setJsonSyntaxError(null);
    } catch (err: any) {
      setJsonSyntaxError(err.message || "Impossible de formater : JSON invalide.");
    }
  };

  const handleLoadSample = () => {
    setJsonText(SAMPLE_IMPORT_JSON);
    setJsonSyntaxError(null);
  };

  const handlePasteSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!jsonText.trim()) {
      setErrorMsg("Veuillez coller le contenu JSON des exercices.");
      return;
    }

    try {
      JSON.parse(jsonText);
    } catch (err: any) {
      setErrorMsg(`Erreur de syntaxe JSON : ${err.message}`);
      return;
    }

    setUploading(true);
    setErrorMsg(null);
    setSuccessMsg(null);

    try {
      const job = await pasteExerciseImportJson({
        json_content: jsonText.trim(),
        filename: pasteFilename.trim() || "exercices_colles.json",
      });
      setSuccessMsg(`Contenu JSON analysé avec succès (${job.total_rows} ligne(s)). Redirection vers le lot...`);
      setTimeout(() => {
        navigate(`/admin/exercises/import/jobs/${job.id}`);
      }, 1000);
    } catch (err: any) {
      setErrorMsg(err.message || "Échec de l'analyse du JSON collé.");
    } finally {
      setUploading(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "completed":
        return <Badge className="bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30">Terminé</Badge>;
      case "processing":
      case "validating":
        return <Badge className="bg-blue-500/15 text-blue-700 dark:text-blue-400 border-blue-500/30">En cours</Badge>;
      case "failed":
        return <Badge variant="destructive">Échoué</Badge>;
      default:
        return <Badge variant="outline" className="text-muted-foreground">{status}</Badge>;
    }
  };

  return (
    <AdminLayout
      headerTitle="Mass Exercise Import Studio"
      headerActions={
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" asChild>
            <Link to="/admin/exercises">
              <ArrowLeft className="w-4 h-4 mr-1.5" />
              Bibliothèque
            </Link>
          </Button>
          <Button variant="outline" size="sm" onClick={loadJobs} disabled={loading}>
            <RefreshCw className={`w-4 h-4 mr-1.5 ${loading ? "animate-spin" : ""}`} />
            Actualiser
          </Button>
        </div>
      }
    >
      {/* Alert Messages */}
      {errorMsg && (
        <div className="p-3 bg-destructive/10 border border-destructive/20 rounded-md flex items-center gap-2 text-destructive text-sm">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}
      {successMsg && (
        <div className="p-3 bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 rounded-md flex items-center gap-2 text-emerald-800 dark:text-emerald-300 text-sm">
          <CheckCircle className="w-4 h-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Main Import Card with Mode Toggle */}
      <Card>
        <CardHeader className="pb-3 border-b flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <CardTitle className="text-base font-semibold flex items-center gap-2">
              <Upload className="w-5 h-5 text-primary" />
              Importer un Lot d'Exercices
            </CardTitle>
            <p className="text-xs text-muted-foreground mt-0.5">
              Les exercices importés sont d'abord isolés dans une zone de staging sécurisée en brouillon.
            </p>
          </div>

          {/* Mode Switcher */}
          <div className="flex items-center p-1 bg-muted rounded-lg border text-xs self-start sm:self-auto">
            <button
              type="button"
              onClick={() => {
                setImportMode("upload");
                setErrorMsg(null);
              }}
              className={`px-3 py-1.5 rounded-md font-medium transition-all flex items-center gap-1.5 ${
                importMode === "upload"
                  ? "bg-background text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <Upload className="w-3.5 h-3.5" /> Téléverser un fichier
            </button>
            <button
              type="button"
              onClick={() => {
                setImportMode("paste");
                setErrorMsg(null);
              }}
              className={`px-3 py-1.5 rounded-md font-medium transition-all flex items-center gap-1.5 ${
                importMode === "paste"
                  ? "bg-background text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <ClipboardPaste className="w-3.5 h-3.5" /> Coller du JSON
            </button>
          </div>
        </CardHeader>

        <CardContent className="pt-4">
          {importMode === "upload" ? (
            /* Upload Dropzone Tab */
            <form onSubmit={handleUpload} className="space-y-4">
              <div className="border-2 border-dashed border-border rounded-lg p-6 text-center hover:border-primary/50 transition-colors bg-muted/10">
                <div className="flex justify-center gap-3 mb-3">
                  <FileText className="w-8 h-8 text-blue-500" />
                  <FileSpreadsheet className="w-8 h-8 text-emerald-500" />
                </div>
                <p className="text-sm font-medium text-foreground">
                  Glissez-déposez un fichier JSON ou CSV ici, ou cliquez pour parcourir
                </p>
                <p className="text-xs text-muted-foreground mt-1">
                  Formats acceptés : <code className="font-mono text-xs">.json</code>, <code className="font-mono text-xs">.csv</code> (max. 10 Mo)
                </p>
                <input
                  id="file-upload-input"
                  type="file"
                  accept=".json,.csv"
                  onChange={handleFileChange}
                  className="hidden"
                />
                <label
                  htmlFor="file-upload-input"
                  className="mt-4 inline-flex items-center justify-center px-4 py-2 border rounded-md text-xs font-medium cursor-pointer bg-background hover:bg-muted shadow-sm"
                >
                  Parcourir les fichiers
                </label>

                {selectedFile && (
                  <div className="mt-4 p-2 bg-primary/10 rounded border border-primary/20 text-xs inline-flex items-center gap-2">
                    <span className="font-semibold text-primary">{selectedFile.name}</span>
                    <span className="text-muted-foreground">({(selectedFile.size / 1024).toFixed(1)} Ko)</span>
                  </div>
                )}
              </div>

              <div className="flex justify-end">
                <Button
                  type="submit"
                  disabled={!selectedFile || uploading}
                  className="bg-primary text-primary-foreground text-xs"
                >
                  {uploading ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" />
                      Analyse du lot en cours...
                    </>
                  ) : (
                    <>
                      <Upload className="w-3.5 h-3.5 mr-1.5" />
                      Téléverser et analyser le lot
                    </>
                  )}
                </Button>
              </div>
            </form>
          ) : (
            /* Paste JSON Tab */
            <form onSubmit={handlePasteSubmit} className="space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div className="flex-1 max-w-sm">
                  <label htmlFor="paste-filename" className="text-xs font-semibold text-muted-foreground block mb-1">
                    Nom du lot (Optionnel)
                  </label>
                  <Input
                    id="paste-filename"
                    placeholder="e.g. exercices_b2_subjonctif.json"
                    value={pasteFilename}
                    onChange={(e) => setPasteFilename(e.target.value)}
                    className="h-8 text-xs"
                  />
                </div>

                <div className="flex items-center gap-2 self-end sm:self-auto">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={handleLoadSample}
                    className="h-8 text-xs flex items-center gap-1"
                  >
                    <Sparkles className="w-3.5 h-3.5 text-primary" /> Insérer un exemple
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={!jsonText.trim()}
                    onClick={handleFormatJson}
                    className="h-8 text-xs flex items-center gap-1"
                  >
                    <Code2 className="w-3.5 h-3.5" /> Formater JSON
                  </Button>
                </div>
              </div>

              <div>
                <label htmlFor="json-paste-area" className="text-xs font-semibold text-muted-foreground block mb-1">
                  Contenu JSON des Exercices *
                </label>
                <Textarea
                  id="json-paste-area"
                  aria-label="Contenu JSON des Exercices"
                  placeholder='Collez ici votre JSON (objet versionné tef.exercise.import.v1 ou tableau d&apos;exercices [...])'
                  value={jsonText}
                  onChange={(e) => handleJsonTextChange(e.target.value)}
                  rows={12}
                  className="font-mono text-xs leading-relaxed bg-muted/20 border-input"
                />
              </div>

              {jsonSyntaxError && (
                <div className="p-2.5 bg-destructive/10 border border-destructive/20 rounded text-xs text-destructive flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0" />
                  <span>Erreur de syntaxe : {jsonSyntaxError}</span>
                </div>
              )}

              <div className="flex items-center justify-between text-xs text-muted-foreground pt-1">
                <span>
                  {jsonText.length > 0 ? `${jsonText.length} caractères` : "Zone de texte vide"}
                </span>

                <Button
                  type="submit"
                  disabled={!jsonText.trim() || !!jsonSyntaxError || uploading}
                  className="bg-emerald-600 hover:bg-emerald-700 text-white text-xs"
                >
                  {uploading ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" />
                      Analyse du JSON en cours...
                    </>
                  ) : (
                    <>
                      <ClipboardPaste className="w-3.5 h-3.5 mr-1.5" />
                      Analyser et importer le JSON
                    </>
                  )}
                </Button>
              </div>
            </form>
          )}
        </CardContent>
      </Card>

      {/* Unified All-Lines Staging Table */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-semibold text-foreground">
            Toutes les Questions en Staging (Vue Unifiée)
          </h3>
          <span className="text-xs text-muted-foreground">
            Toutes les lignes de tous les lots regroupées dans une table unique
          </span>
        </div>
        <UnifiedStagedQuestionsTable key={refreshTrigger} onRefreshParent={loadJobs} />
      </div>

      {/* Import Jobs History Table (Shadcn Table) */}
      <Card>
        <CardHeader className="pb-3 border-b flex flex-row items-center justify-between">
          <div>
            <CardTitle className="text-sm font-semibold">Lots & Fichiers d'Origine</CardTitle>
            <p className="text-xs text-muted-foreground">Historique des fichiers téléversés ou collés</p>
          </div>
          <Badge variant="outline" className="text-xs">{jobs.length} lot(s)</Badge>
        </CardHeader>
        <CardContent className="pt-2 p-0">
          {loading ? (
            <div className="py-8 text-center">
              <Loader2 className="w-5 h-5 animate-spin text-primary mx-auto mb-1" />
              <p className="text-xs text-muted-foreground">Chargement des lots...</p>
            </div>
          ) : jobs.length === 0 ? (
            <div className="py-8 text-center text-muted-foreground text-xs">
              Aucun lot d'importation enregistré.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader className="bg-muted/50 border-b">
                  <TableRow>
                    <TableHead className="py-2.5 px-4 font-semibold text-xs">Lot & Fichier</TableHead>
                    <TableHead className="py-2.5 px-4 font-semibold text-xs">Format</TableHead>
                    <TableHead className="py-2.5 px-4 font-semibold text-xs">Lignes Totales</TableHead>
                    <TableHead className="py-2.5 px-4 font-semibold text-xs">Validées</TableHead>
                    <TableHead className="py-2.5 px-4 font-semibold text-xs">Prêtes / Commises</TableHead>
                    <TableHead className="py-2.5 px-4 font-semibold text-xs">Statut</TableHead>
                    <TableHead className="py-2.5 px-4 font-semibold text-xs">Date de Création</TableHead>
                    <TableHead className="py-2.5 px-4 text-right font-semibold text-xs">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {jobs.map((job) => (
                    <TableRow key={job.id} className="hover:bg-muted/30 transition-colors text-xs">
                      <TableCell className="py-2.5 px-4 font-medium">
                        <div className="font-semibold text-foreground">{job.filename || "Fichier sans nom"}</div>
                        <div className="font-mono text-[11px] text-muted-foreground select-all">{job.id.slice(0, 8)}...</div>
                      </TableCell>
                      <TableCell className="py-2.5 px-4">
                        <Badge variant="secondary" className="uppercase font-mono text-[10px]">
                          {job.format}
                        </Badge>
                      </TableCell>
                      <TableCell className="py-2.5 px-4 font-semibold">{job.total_rows}</TableCell>
                      <TableCell className="py-2.5 px-4">
                        <span className="text-emerald-600 font-semibold">{job.valid_rows}</span>
                        {(job.error_rows ?? job.invalid_rows ?? 0) > 0 && (
                          <span className="text-destructive ml-1">({job.error_rows ?? job.invalid_rows} erreurs)</span>
                        )}
                      </TableCell>
                      <TableCell className="py-2.5 px-4">
                        <span className="font-semibold">{job.ready_rows ?? 0}</span> / {job.committed_rows ?? 0}
                      </TableCell>
                      <TableCell className="py-2.5 px-4">{getStatusBadge(job.status)}</TableCell>
                      <TableCell className="py-2.5 px-4 text-muted-foreground">
                        {new Date(job.created_at).toLocaleString("fr-FR")}
                      </TableCell>
                      <TableCell className="py-2.5 px-4 text-right">
                        <div className="flex items-center justify-end gap-1">
                          <Button size="sm" variant="outline" asChild className="h-7 text-xs">
                            <Link to={`/admin/exercises/import/jobs/${job.id}`}>
                              <Eye className="w-3.5 h-3.5 mr-1" /> Inspecter
                            </Link>
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => {
                              setJobToDelete(job);
                              setDeleteJobModalOpen(true);
                            }}
                            className="h-7 w-7 p-0 text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                            title="Supprimer ce lot"
                            aria-label={`Supprimer le lot ${job.filename || job.id}`}
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Lot Deletion Confirmation Dialog */}
      <Dialog open={deleteJobModalOpen && !!jobToDelete} onOpenChange={setDeleteJobModalOpen}>
        <DialogContent className="max-w-md">
          {jobToDelete && (
            <>
              <DialogHeader>
                <DialogTitle className="text-base font-semibold text-destructive flex items-center gap-2">
                  <Trash2 className="w-4 h-4" />
                  Supprimer le lot d'importation
                </DialogTitle>
              </DialogHeader>

              <div className="py-2 text-xs space-y-3">
                <p className="text-muted-foreground leading-relaxed">
                  Êtes-vous sûr de vouloir supprimer définitivement ce lot et l'ensemble de ses questions en staging ?
                </p>

                <div className="p-2.5 bg-muted/40 rounded border space-y-1">
                  <div className="font-semibold text-foreground">
                    {jobToDelete.filename || jobToDelete.id}
                  </div>
                  <div className="text-muted-foreground">
                    {jobToDelete.total_rows} question(s) au total ({jobToDelete.valid_rows} valides, {jobToDelete.invalid_rows ?? jobToDelete.error_rows ?? 0} erreurs)
                  </div>
                </div>

                <div className="p-2.5 bg-destructive/10 border border-destructive/20 rounded text-[11px] text-destructive space-y-1">
                  <div>⚠️ Toutes les questions en staging appartenant à ce lot seront définitivement purgées.</div>
                  <div>ℹ️ Les exercices déjà commis dans la bibliothèque d'exercices resteront intacts.</div>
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
                  onClick={handleConfirmDeleteJob}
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
