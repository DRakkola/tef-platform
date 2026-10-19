import React, { useEffect, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { AdminLayout } from "../AdminLayout";
import {
  fetchExercise,
  createExercise,
  updateExercise,
  publishExercise,
} from "../api";
import { ExercisePreviewCard } from "./components/ExercisePreviewCard";
import { TaxonomyPicker, type SkillTagConfig } from "./components/TaxonomyPicker";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import {
  ArrowLeft,
  Save,
  Send,
  Plus,
  Trash2,
  CheckCircle,
  AlertCircle,
  Loader2,
  HelpCircle,
  Eye,
  Settings2,
} from "lucide-react";

interface OptionEditorItem {
  id?: string;
  content: string;
  is_correct: boolean;
  rationale: string;
}

interface ExerciseEditorPageProps {
  mode: "create" | "edit";
}

export const ExerciseEditorPage: React.FC<ExerciseEditorPageProps> = ({ mode }) => {
  const navigate = useNavigate();
  const { id } = useParams<{ id: string }>();

  const [loading, setLoading] = useState(mode === "edit");
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Form State
  const [title, setTitle] = useState("");
  const [prompt, setPrompt] = useState("");
  const [domain, setDomain] = useState("grammar");
  const [level, setLevel] = useState("B2");
  const [difficulty, setDifficulty] = useState(3);
  const [points, setPoints] = useState(5);
  const [instructions, setInstructions] = useState("Complétez avec l'option correcte.");
  const [passageText, setPassageText] = useState("");
  const [mediaUrl, setMediaUrl] = useState("");
  const [explanation, setExplanation] = useState("");
  const [skillTags, setSkillTags] = useState<SkillTagConfig[]>([]);

  const [options, setOptions] = useState<OptionEditorItem[]>([
    { id: "opt-1", content: "", is_correct: true, rationale: "" },
    { id: "opt-2", content: "", is_correct: false, rationale: "" },
    { id: "opt-3", content: "", is_correct: false, rationale: "" },
  ]);

  // Load existing exercise if editing
  useEffect(() => {
    if (mode === "edit" && id) {
      setLoading(true);
      fetchExercise(id)
        .then((ex) => {
          setTitle(ex.title || "");
          setPrompt(ex.prompt || "");
          setDomain(ex.domain || ex.category || "grammar");
          setLevel(ex.level || "B2");
          setDifficulty(ex.difficulty ?? 3);
          setPoints(ex.points ?? 5);
          setInstructions(ex.instructions || "");
          setPassageText(ex.passage_text || "");
          setMediaUrl(ex.media_url || "");
          setExplanation(ex.explanation || "");

          if (ex.options_payload && Array.isArray(ex.options_payload)) {
            setOptions(
              ex.options_payload.map((opt: any, idx: number) => ({
                id: opt.id || `opt-${idx + 1}`,
                content: opt.content || opt.text || "",
                is_correct: !!opt.is_correct,
                rationale: opt.rationale || "",
              }))
            );
          }

          if (ex.skills && Array.isArray(ex.skills)) {
            setSkillTags(
              ex.skills.map((s: any) => ({
                skill_id: s.skill_id,
                subskill_id: s.subskill_id || null,
                role: s.role || "primary",
                weight: s.weight ?? 1.0,
              }))
            );
          }
        })
        .catch((err) => {
          setErrorMsg(err.message || "Impossible de charger l'exercice.");
        })
        .finally(() => {
          setLoading(false);
        });
    }
  }, [mode, id]);

  const handleCorrectOptionChange = (selectedIndex: number) => {
    setOptions(
      options.map((opt, idx) => ({
        ...opt,
        is_correct: idx === selectedIndex,
      }))
    );
  };

  const handleOptionContentChange = (index: number, content: string) => {
    const updated = [...options];
    updated[index].content = content;
    setOptions(updated);
  };

  const handleOptionRationaleChange = (index: number, rationale: string) => {
    const updated = [...options];
    updated[index].rationale = rationale;
    setOptions(updated);
  };

  const addOption = () => {
    const nextIdx = options.length + 1;
    setOptions([
      ...options,
      {
        id: `opt-${nextIdx}`,
        content: "",
        is_correct: false,
        rationale: "",
      },
    ]);
  };

  const removeOption = (index: number) => {
    if (options.length <= 2) {
      setErrorMsg("Un exercice doit comporter au minimum 2 options.");
      return;
    }
    const wasCorrect = options[index].is_correct;
    const updated = options.filter((_, idx) => idx !== index);
    if (wasCorrect && updated.length > 0) {
      updated[0].is_correct = true;
    }
    setOptions(updated);
  };

  const validateForm = (): boolean => {
    setErrorMsg(null);
    if (!title.trim()) {
      setErrorMsg("Le titre de l'exercice est requis.");
      return false;
    }
    if (!prompt.trim()) {
      setErrorMsg("L'énoncé (prompt) de l'exercice est requis.");
      return false;
    }
    const filledOptions = options.filter((o) => o.content.trim().length > 0);
    if (filledOptions.length < 2) {
      setErrorMsg("L'exercice doit comporter au moins 2 options non vides.");
      return false;
    }
    const correctOptions = filledOptions.filter((o) => o.is_correct);
    if (correctOptions.length !== 1) {
      setErrorMsg("L'exercice doit avoir exactement UNE réponse correcte (format single_choice).");
      return false;
    }
    return true;
  };

  const handleSubmit = async (publishImmediately: boolean) => {
    if (!validateForm()) return;

    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);

    const validOptionsPayload = options
      .filter((o) => o.content.trim().length > 0)
      .map((o, idx) => ({
        id: o.id || `opt-${idx + 1}`,
        content: o.content.trim(),
        is_correct: o.is_correct,
        rationale: o.rationale.trim() || null,
      }));

    const payload = {
      title: title.trim(),
      prompt: prompt.trim(),
      domain,
      category: domain,
      level,
      difficulty,
      points,
      response_type: "single_choice",
      instructions: instructions.trim() || undefined,
      passage_text: passageText.trim() || null,
      media_url: mediaUrl.trim() || null,
      explanation: explanation.trim() || undefined,
      options_payload: validOptionsPayload,
      skill_tags: skillTags,
      status: "draft" as const,
    };

    try {
      let exerciseId = id;
      if (mode === "create") {
        const created = await createExercise(payload);
        exerciseId = created.id;
      } else if (id) {
        await updateExercise(id, payload);
      }

      if (publishImmediately && exerciseId) {
        await publishExercise(exerciseId);
        setSuccessMsg("Exercice enregistré et publié avec succès.");
      } else {
        setSuccessMsg("Exercice enregistré en brouillon avec succès.");
      }

      setTimeout(() => {
        if (exerciseId) {
          navigate(`/admin/exercises/${exerciseId}`);
        } else {
          navigate("/admin/exercises");
        }
      }, 1000);
    } catch (err: any) {
      setErrorMsg(err.message || "Une erreur est survenue lors de l'enregistrement.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <AdminLayout headerTitle={mode === "create" ? "Créer un Exercice" : "Modifier l'Exercice"}>
        <div className="flex flex-col items-center justify-center min-h-[300px]">
          <Loader2 className="w-8 h-8 animate-spin text-primary mb-2" />
          <p className="text-sm text-muted-foreground">Chargement des données de l'exercice...</p>
        </div>
      </AdminLayout>
    );
  }

  return (
    <AdminLayout
      headerTitle={mode === "create" ? "Créer un Exercice" : `Modifier l'Exercice : ${title || id}`}
      headerActions={
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" asChild>
            <Link to={id ? `/admin/exercises/${id}` : "/admin/exercises"}>
              <ArrowLeft className="w-4 h-4 mr-1.5" />
              Retour
            </Link>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={saving}
            onClick={() => handleSubmit(false)}
          >
            {saving ? <Loader2 className="w-4 h-4 mr-1.5 animate-spin" /> : <Save className="w-4 h-4 mr-1.5" />}
            Enregistrer brouillon
          </Button>
          <Button
            size="sm"
            disabled={saving}
            onClick={() => handleSubmit(true)}
            className="bg-emerald-600 hover:bg-emerald-700 text-white"
          >
            {saving ? <Loader2 className="w-4 h-4 mr-1.5 animate-spin" /> : <Send className="w-4 h-4 mr-1.5" />}
            Enregistrer et publier
          </Button>
        </div>
      }
    >
      {/* Notifications */}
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

      {/* Main Form & Live Preview Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left column: Editor (7 cols) */}
        <div className="lg:col-span-7 space-y-6">
          {/* Metadata Card */}
          <Card>
            <CardHeader className="pb-3 border-b">
              <CardTitle className="text-sm font-semibold flex items-center gap-2">
                <Settings2 className="w-4 h-4 text-primary" />
                Métadonnées & Configuration
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 pt-4">
              <div>
                <Label htmlFor="ex-title" className="text-xs font-semibold">Titre de l'exercice *</Label>
                <Input
                  id="ex-title"
                  placeholder="e.g. Subjonctif après 'Bien que'"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="mt-1"
                />
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div>
                  <Label htmlFor="ex-domain" className="text-xs font-semibold">Domaine</Label>
                  <select
                    id="ex-domain"
                    value={domain}
                    onChange={(e) => setDomain(e.target.value)}
                    className="w-full h-9 px-2 mt-1 rounded-md border border-input bg-background text-sm"
                  >
                    <option value="reading">Compréhension écrite (reading)</option>
                    <option value="listening">Compréhension orale (listening)</option>
                    <option value="writing">Expression écrite (writing)</option>
                    <option value="speaking">Expression orale (speaking)</option>
                    <option value="grammar">Grammaire (grammar)</option>
                    <option value="vocabulary">Vocabulaire (vocabulary)</option>
                    <option value="conjugation">Conjugaison (conjugation)</option>
                  </select>
                </div>

                <div>
                  <Label htmlFor="ex-level" className="text-xs font-semibold">Niveau CECR</Label>
                  <select
                    id="ex-level"
                    value={level}
                    onChange={(e) => setLevel(e.target.value)}
                    className="w-full h-9 px-2 mt-1 rounded-md border border-input bg-background text-sm"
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
                  <Label htmlFor="ex-diff" className="text-xs font-semibold">Difficulté (1-5)</Label>
                  <Input
                    id="ex-diff"
                    type="number"
                    min={1}
                    max={5}
                    value={difficulty}
                    onChange={(e) => setDifficulty(parseInt(e.target.value) || 3)}
                    className="mt-1"
                  />
                </div>

                <div>
                  <Label htmlFor="ex-points" className="text-xs font-semibold">Points</Label>
                  <Input
                    id="ex-points"
                    type="number"
                    min={1}
                    value={points}
                    onChange={(e) => setPoints(parseInt(e.target.value) || 5)}
                    className="mt-1"
                  />
                </div>
              </div>

              <div>
                <Label htmlFor="ex-instructions" className="text-xs font-semibold">Consignes de passation</Label>
                <Input
                  id="ex-instructions"
                  placeholder="e.g. Complétez avec l'option correcte."
                  value={instructions}
                  onChange={(e) => setInstructions(e.target.value)}
                  className="mt-1"
                />
              </div>

              <div>
                <Label htmlFor="ex-passage" className="text-xs font-semibold">Texte support / Contexte (Optionnel)</Label>
                <Textarea
                  id="ex-passage"
                  placeholder="Paragraphe ou document de référence pour l'exercice..."
                  value={passageText}
                  onChange={(e) => setPassageText(e.target.value)}
                  rows={3}
                  className="mt-1 text-sm"
                />
              </div>

              <div>
                <Label htmlFor="ex-media" className="text-xs font-semibold">URL Média / Audio (Optionnel)</Label>
                <Input
                  id="ex-media"
                  placeholder="https://..."
                  value={mediaUrl}
                  onChange={(e) => setMediaUrl(e.target.value)}
                  className="mt-1"
                />
              </div>
            </CardContent>
          </Card>

          {/* Prompt & Options Card */}
          <Card>
            <CardHeader className="pb-3 border-b flex flex-row items-center justify-between">
              <div>
                <CardTitle className="text-sm font-semibold">Énoncé & Options de Réponse</CardTitle>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Format : Choix unique (<code className="font-mono text-xs">single_choice</code>). Exactement une option correcte.
                </p>
              </div>
              <Button type="button" variant="outline" size="sm" onClick={addOption} className="h-8 text-xs">
                <Plus className="w-3.5 h-3.5 mr-1" /> Ajouter une option
              </Button>
            </CardHeader>

            <CardContent className="space-y-4 pt-4">
              <div>
                <Label htmlFor="ex-prompt" className="text-xs font-semibold">Énoncé / Question *</Label>
                <Textarea
                  id="ex-prompt"
                  placeholder="e.g. Bien qu'il ___ (faire) froid, nous sortons."
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  rows={2}
                  className="mt-1 text-sm font-medium"
                />
              </div>

              {/* Options list */}
              <div className="space-y-3 pt-2">
                <Label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider block">
                  Options & Distracteurs
                </Label>

                {options.map((opt, idx) => (
                  <div
                    key={idx}
                    className={`p-3 rounded-lg border transition-all ${
                      opt.is_correct
                        ? "border-emerald-500/60 bg-emerald-50/30 dark:bg-emerald-950/10"
                        : "border-border bg-card"
                    }`}
                  >
                    <div className="flex items-center gap-3 mb-2">
                      <label className="flex items-center gap-2 cursor-pointer select-none">
                        <input
                          type="radio"
                          name="correct-option"
                          checked={opt.is_correct}
                          onChange={() => handleCorrectOptionChange(idx)}
                          className="w-4 h-4 text-emerald-600 focus:ring-emerald-500"
                        />
                        <span className={`text-xs font-medium ${opt.is_correct ? "text-emerald-700 dark:text-emerald-400 font-semibold" : "text-muted-foreground"}`}>
                          {opt.is_correct ? "Réponse Correcte" : "Option Distractrice"}
                        </span>
                      </label>

                      <div className="ml-auto flex items-center gap-1">
                        <span className="text-[11px] font-mono text-muted-foreground">#{idx + 1}</span>
                        {options.length > 2 && (
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            onClick={() => removeOption(idx)}
                            className="h-7 w-7 p-0 text-destructive hover:bg-destructive/10"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </Button>
                        )}
                      </div>
                    </div>

                    <div className="space-y-2">
                      <Input
                        placeholder={`Texte de l'option ${idx + 1}...`}
                        value={opt.content}
                        onChange={(e) => handleOptionContentChange(idx, e.target.value)}
                        className="text-sm"
                      />
                      <Input
                        placeholder={`Justification pédagogique pour cette option (pourquoi est-elle ${opt.is_correct ? "correcte" : "incorrecte"})...`}
                        value={opt.rationale}
                        onChange={(e) => handleOptionRationaleChange(idx, e.target.value)}
                        className="text-xs text-muted-foreground bg-muted/20"
                      />
                    </div>
                  </div>
                ))}
              </div>

              <div>
                <Label htmlFor="ex-explanation" className="text-xs font-semibold">Explication Pédagogique Globale</Label>
                <Textarea
                  id="ex-explanation"
                  placeholder="Explication détaillée de la règle grammaticale ou du point lexical..."
                  value={explanation}
                  onChange={(e) => setExplanation(e.target.value)}
                  rows={2}
                  className="mt-1 text-sm"
                />
              </div>
            </CardContent>
          </Card>

          {/* Taxonomy Card */}
          <Card>
            <CardHeader className="pb-3 border-b">
              <CardTitle className="text-sm font-semibold flex items-center gap-2">
                <HelpCircle className="w-4 h-4 text-primary" />
                Alignement Taxonomie TEF
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-4">
              <TaxonomyPicker value={skillTags} onChange={setSkillTags} />
            </CardContent>
          </Card>
        </div>

        {/* Right column: Live Student / Admin Preview (5 cols) */}
        <div className="lg:col-span-5 space-y-4">
          <div className="sticky top-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold flex items-center gap-1.5 text-foreground">
                <Eye className="w-4 h-4 text-primary" />
                Aperçu en Direct
              </h3>
              <span className="text-xs text-muted-foreground">Mise à jour instantanée</span>
            </div>

            <ExercisePreviewCard
              title={title}
              prompt={prompt || "L'énoncé de l'exercice s'affichera ici..."}
              category={domain}
              level={level}
              difficulty={difficulty}
              points={points}
              instructions={instructions}
              passage_text={passageText}
              explanation={explanation}
              options={options}
              showAdminSolution={true}
            />
          </div>
        </div>
      </div>
    </AdminLayout>
  );
};
