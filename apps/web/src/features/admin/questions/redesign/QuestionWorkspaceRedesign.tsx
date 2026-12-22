import React, { useState, useEffect } from "react";
import { useParams, useNavigate, useSearchParams } from "react-router-dom";
import {
  FileEdit,
  UserCheck,
  Award,
  Settings2,
  ShieldCheck,
  X,
  CheckCircle2,
  AlertCircle,
  Loader2,
} from "lucide-react";
import { AdminLayout } from "../../AdminLayout";
import { QuestionWorkspaceActionBar } from "./QuestionWorkspaceActionBar";
import { QuestionMainEditorTab } from "./QuestionMainEditorTab";
import type { OptionImageUpdate } from "./QuestionOptionImageField";
import { optionImageEditSchema } from "./questionOptionImages";
import { QuestionStudentSimulatorTab } from "./QuestionStudentSimulatorTab";
import { QuestionMetadataQualityTab } from "./QuestionMetadataQualityTab";
import { QuestionSettingsTab } from "./QuestionSettingsTab";
import { QuestionQualityTab } from "./QuestionQualityTab";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { Label } from "@/components/ui/label";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  getQuestion,
  createQuestion,
  updateQuestion,
  validateQuestion,
  submitQuestionForReview,
  approveQuestion,
  rejectQuestion,
  publishQuestion,
  createDraftVersion,
} from "@/features/admin/api";
import { Button } from "@/components/ui/button";
import { questionPatch } from "../bank/questionPatch";
import { QuestionBankPreview } from "../bank/QuestionBankPreview";
import type { BankStimulus } from "../bank/contracts";
import type {
  QuestionItem,
  CognitiveComplexityLevel,
  QuestionValidationResult,
} from "../../types";

interface QuestionWorkspaceRedesignProps {
  mode: "create" | "edit";
}

const DEFAULT_NEW_QUESTION: Partial<QuestionItem> = {
  question_type: "single_choice",
  prompt: "",
  target_cefr: "B1",
  level: "B1",
  difficulty: 3,
  item_difficulty: 3,
  cognitive_complexity: "understand",
  points: 1,
  penalty_points: 0,
  status: "draft",
  version: 1,
  options: [
    { content: "", is_correct: true, order_index: 0, explanation: "" },
    { content: "", is_correct: false, order_index: 1, explanation: "" },
    { content: "", is_correct: false, order_index: 2, explanation: "" },
    { content: "", is_correct: false, order_index: 3, explanation: "" },
  ],
  skill_tags: [],
};

export const QuestionWorkspaceRedesign: React.FC<
  QuestionWorkspaceRedesignProps
> = ({ mode }) => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  // Normalize legacy tab names (e.g. "content" -> "editor")
  const rawTab = searchParams.get("tab");
  const normalizedTab = (rawTab === "content" ? "editor" : rawTab) || "editor";
  const activeTab = [
    "editor",
    "simulator",
    "metadata",
    "settings",
    "quality",
  ].includes(normalizedTab)
    ? normalizedTab
    : "editor";

  const [question, setQuestion] =
    useState<Partial<QuestionItem>>(DEFAULT_NEW_QUESTION);
  const [originalQuestion, setOriginalQuestion] =
    useState<Partial<QuestionItem>>(DEFAULT_NEW_QUESTION);
  const [isLoading, setIsLoading] = useState(mode === "edit");
  const [isSaving, setIsSaving] = useState(false);
  const [optionUploads, setOptionUploads] = useState(0);
  const [isValidating, setIsValidating] = useState(false);
  const [alertMsg, setAlertMsg] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);
  const [validationReport, setValidationReport] =
    useState<QuestionValidationResult | null>(null);

  useEffect(() => {
    if (mode === "edit" && id) {
      loadQuestion(id);
    } else {
      setQuestion(DEFAULT_NEW_QUESTION);
      setOriginalQuestion(DEFAULT_NEW_QUESTION);
      setIsLoading(false);
    }
  }, [mode, id]);

  const loadQuestion = async (qId: string) => {
    setIsLoading(true);
    try {
      const data = await getQuestion(qId);
      setQuestion(data);
      setOriginalQuestion(data);
    } catch (err: any) {
      setAlertMsg({
        type: "error",
        text: err.message || "Impossible de charger la question.",
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleTabChange = (tabKey: string) => {
    setSearchParams({ tab: tabKey });
  };

  const handlePatch = (patch: Partial<QuestionItem>) => {
    setQuestion((prev) => ({ ...prev, ...patch }));
    setValidationReport(null);
  };

  const handleOptionImageChange = (index: number, id: string | undefined, update: OptionImageUpdate) => {
    setQuestion((current) => ({
      ...current,
      options: current.options?.map((option, position) =>
        (id ? option.id === id : position === index && !option.id)
          ? { ...option, image: update(option.image) } : option,
      ),
    }));
    setValidationReport(null);
  };

  const handleSharedDocumentSaved = (doc: BankStimulus) => {
    const patch = (previous: Partial<QuestionItem>): Partial<QuestionItem> => ({
      ...previous,
      stimulus: {
        ...previous.stimulus,
        id: doc.id,
        title: doc.title,
        version: doc.version,
        content_text: doc.content_text,
        content: doc.content_text,
        modality: doc.modality,
        text_format: doc.text_format,
        student_presentation: doc.student_presentation,
        content_blocks: doc.content_blocks,
      },
    });
    setQuestion(patch);
    setOriginalQuestion(patch);
    setValidationReport(null);
  };

  const isDirty = JSON.stringify(question) !== JSON.stringify(originalQuestion);

  // SAVE ACTION
  const handleSave = async () => {
    if (optionUploads > 0) {
      setAlertMsg({ type: "error", text: "Attendez la fin du téléversement des images." });
      return;
    }
    if (!question.prompt?.trim()) {
      setAlertMsg({
        type: "error",
        text: "Veuillez renseigner l'énoncé de la question.",
      });
      handleTabChange("editor");
      return;
    }
    const missingImageDescription = question.options?.findIndex(
      (option) => option.image && !optionImageEditSchema.safeParse(option.image).success,
    ) ?? -1;
    if (mode === "create" && !question.tef_section) {
      setAlertMsg({ type: "error", text: "Choisissez la section TEF de cette question." });
      handleTabChange("settings");
      return;
    }
    if (missingImageDescription >= 0) {
      setAlertMsg({
        type: "error",
        text: `Renseignez le texte alternatif de l’option ${String.fromCharCode(65 + missingImageDescription)}.`,
      });
      handleTabChange("editor");
      return;
    }

    setIsSaving(true);
    setAlertMsg(null);
    try {
      if (mode === "create" || !question.id) {
        await createQuestion({
          tef_section: question.tef_section || undefined,
          prompt: question.prompt.trim(),
          question_type: question.question_type || "single_choice",
          response_type: question.response_type,
          stimulus_id: question.stimulus_id || undefined,
          stimulus_text: question.stimulus_text || undefined,
          stimulus_title:
            (question as any).stimulus_title ||
            question.stimulus?.title ||
            undefined,
          audio_url: question.audio_url || undefined,
          media_url: question.media_url || undefined,
          target_cefr: question.target_cefr || question.level || "B1",
          level: question.target_cefr || question.level || "B1",
          item_difficulty: question.difficulty ?? 3,
          difficulty: question.difficulty ?? 3,
          cognitive_complexity:
            (question.cognitive_complexity as CognitiveComplexityLevel) ||
            "understand",
          task_type_id: question.task_type_id || undefined,
          explanation: question.explanation || undefined,
          points: question.points ?? 1,
          penalty_points: question.penalty_points ?? 0,
          options: question.options,
          skill_tags: question.skill_tags?.map((t) => ({
            skill_id: t.skill_id,
            role: t.role || "primary",
            weight: t.weight ?? 1.0,
            context: t.context,
          })),
          scoring_payload: question.scoring_payload,
        });
        navigate("/admin/questions", {
          replace: true,
          state: { successMessage: "Question créée avec succès en brouillon." },
        });
      } else {
        const updated = await updateQuestion(
          question.id,
          questionPatch(question, originalQuestion),
        );
        setQuestion(updated);
        setOriginalQuestion(updated);
        setAlertMsg({
          type: "success",
          text: "Modifications enregistrées avec succès.",
        });
      }
    } catch (err: any) {
      setAlertMsg({
        type: "error",
        text: err.message || "Erreur lors de l'enregistrement.",
      });
    } finally {
      setIsSaving(false);
    }
  };

  // VALIDATE ACTION
  const handleValidate = async () => {
    if (!question.id) return;
    handleTabChange("quality");
    if (isDirty) {
      setAlertMsg({
        type: "error",
        text: "Enregistrez vos modifications avant de lancer les contrôles.",
      });
      return;
    }
    setIsValidating(true);
    setAlertMsg(null);
    try {
      const res = await validateQuestion(question.id);
      setValidationReport(res);
      if (res.is_valid) {
        setAlertMsg({
          type: "success",
          text: "Les contrôles automatiques de la question sont réussis.",
        });
      } else {
        const blkCount = res.errors?.length || 0;
        const wrnCount = res.warnings?.length || 0;
        setAlertMsg({
          type: "error",
          text: `Audit qualité : ${blkCount} anomalie(s) bloquante(s), ${wrnCount} avertissement(s).`,
        });
      }
    } catch (err: any) {
      setAlertMsg({
        type: "error",
        text: err.message || "Échec de l'audit qualité.",
      });
    } finally {
      setIsValidating(false);
    }
  };

  // LIFECYCLE WORKFLOW ACTIONS
  const handleSubmitReview = async () => {
    if (!question.id) return;
    setIsSaving(true);
    try {
      const updated = await submitQuestionForReview(question.id);
      setQuestion(updated);
      setOriginalQuestion(updated);
      setAlertMsg({
        type: "success",
        text: "Question soumise pour révision éditoriale avec succès.",
      });
    } catch (err: any) {
      setAlertMsg({
        type: "error",
        text: err.message || "Impossible de soumettre pour révision.",
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleApprove = async () => {
    if (!question.id) return;
    setIsSaving(true);
    try {
      const updated = await approveQuestion(question.id);
      setQuestion(updated);
      setOriginalQuestion(updated);
      setAlertMsg({
        type: "success",
        text: "Question validée et approuvée avec succès.",
      });
    } catch (err: any) {
      setAlertMsg({
        type: "error",
        text: err.message || "Impossible d'approuver la question.",
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleReject = async () => {
    if (!question.id) return;
    setIsSaving(true);
    try {
      const updated = await rejectQuestion(
        question.id,
        "Modifications didactiques requises",
      );
      setQuestion(updated);
      setOriginalQuestion(updated);
      setAlertMsg({
        type: "success",
        text: "Question renvoyée à l'auteur pour modifications.",
      });
    } catch (err: any) {
      setAlertMsg({
        type: "error",
        text: err.message || "Impossible de rejeter la question.",
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handlePublish = async () => {
    if (!question.id) return;
    setIsSaving(true);
    try {
      const updated = await publishQuestion(question.id);
      setQuestion(updated);
      setOriginalQuestion(updated);
      setAlertMsg({
        type: "success",
        text: "Question publiée dans la banque d'évaluation officielle.",
      });
    } catch (err: any) {
      setAlertMsg({
        type: "error",
        text: err.message || "Impossible de publier la question.",
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleCreateDraftVersion = async () => {
    if (!question.id) return;
    setIsSaving(true);
    try {
      const newDraft = await createDraftVersion(question.id);
      setAlertMsg({
        type: "success",
        text: `Nouvelle version brouillon v${newDraft.version} créée.`,
      });
      navigate(`/admin/questions/${newDraft.id}?tab=editor`);
    } catch (err: any) {
      setAlertMsg({
        type: "error",
        text: err.message || "Impossible de créer une version brouillon.",
      });
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading) {
    return (
      <AdminLayout>
        <div className="py-24 text-center text-sm text-muted-foreground flex items-center justify-center gap-2">
          <Loader2 className="h-4 w-4 animate-spin text-primary" />
          Chargement de l'atelier d'édition...
        </div>
      </AdminLayout>
    );
  }

  const canEdit = mode === "create" || (
    question.can_edit ?? (question.status === "draft" || question.status === "rejected")
  );

  const tabsConfig = [
    { key: "editor", label: "Question", icon: FileEdit },
    { key: "simulator", label: "Aperçu", icon: UserCheck },
    { key: "metadata", label: "Compétences", icon: Award },
    { key: "settings", label: "Réglages", icon: Settings2 },
    { key: "quality", label: "Qualité", icon: ShieldCheck },
  ];

  return (
    <AdminLayout>
      <div className="space-y-6 max-w-6xl mx-auto pb-16">
        {/* Unified Action Bar with Lifecycle Controls */}
        <QuestionWorkspaceActionBar
          question={question}
          isNew={mode === "create"}
          isSaving={isSaving}
          isValidating={isValidating}
          isDirty={isDirty}
          canEdit={canEdit}
          onSave={handleSave}
          onValidate={handleValidate}
          onSubmitReview={handleSubmitReview}
          onApprove={handleApprove}
          onReject={handleReject}
          onPublish={handlePublish}
          onCreateDraftVersion={handleCreateDraftVersion}
        />

        {alertMsg && (
          <Alert
            variant={alertMsg.type === "error" ? "destructive" : "default"}
            className="relative pr-14"
            aria-live="polite"
          >
            {alertMsg.type === "success" ? (
              <CheckCircle2 className="size-4" />
            ) : (
              <AlertCircle className="size-4" />
            )}
            <AlertTitle>
              {alertMsg.type === "success" ? "Terminé" : "Action requise"}
            </AlertTitle>
            <AlertDescription>{alertMsg.text}</AlertDescription>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="absolute right-2 top-2 min-h-11 min-w-11"
              aria-label="Fermer le message"
              onClick={() => setAlertMsg(null)}
            >
              <X className="size-4" />
            </Button>
          </Alert>
        )}
        <Tabs
          value={activeTab}
          onValueChange={handleTabChange}
          className="space-y-6"
        >
          <div className="space-y-2 sm:hidden">
            <Label htmlFor="question-view">Vue de la question</Label>
            <Select
              value={activeTab}
              onValueChange={(value) => {
                if (value) handleTabChange(value);
              }}
            >
              <SelectTrigger id="question-view" className="min-h-11 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {tabsConfig.map((tab) => (
                  <SelectItem key={tab.key} value={tab.key}>
                    {tab.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <TabsList
            className="hidden h-auto w-full grid-cols-5 p-1 sm:grid"
            aria-label="Rubriques de la question"
          >
            {tabsConfig.map((tab) => {
              const Icon = tab.icon;
              return (
                <TabsTrigger
                  key={tab.key}
                  value={tab.key}
                  className="min-h-11 gap-2"
                >
                  <Icon className="size-4" />
                  {tab.label}
                </TabsTrigger>
              );
            })}
          </TabsList>
          <TabsContent value="editor">
            <QuestionMainEditorTab
              question={question}
              onPatch={handlePatch}
              onOptionImageChange={handleOptionImageChange}
              optionUploadPending={optionUploads > 0}
              onOptionUploadChange={(busy) => setOptionUploads((count) => count + (busy ? 1 : -1))}
              onSharedDocumentSaved={handleSharedDocumentSaved}
              disabled={!canEdit || isSaving}
            />
          </TabsContent>
          <TabsContent value="simulator">
            {question.bank_payload ? (
              <QuestionBankPreview question={question} />
            ) : (
              <QuestionStudentSimulatorTab question={question} />
            )}
          </TabsContent>
          <TabsContent value="metadata">
            <QuestionMetadataQualityTab
              question={question}
              onPatch={handlePatch}
              disabled={!canEdit || isSaving}
            />
          </TabsContent>
          <TabsContent value="settings">
            <QuestionSettingsTab
              question={question}
              onPatch={handlePatch}
              disabled={!canEdit || isSaving}
            />
          </TabsContent>
          <TabsContent value="quality">
            <QuestionQualityTab
              question={question}
              report={validationReport}
              isDirty={isDirty}
              isValidating={isValidating}
              onValidate={handleValidate}
              onNavigate={handleTabChange}
            />
          </TabsContent>
        </Tabs>
      </div>
    </AdminLayout>
  );
};
