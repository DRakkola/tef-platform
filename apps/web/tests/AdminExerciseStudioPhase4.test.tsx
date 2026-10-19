/**
 * Comprehensive frontend tests for Phase 4: Complete Admin Exercise Studio
 * & Mass Import Studio.
 */

import React from "react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { ExerciseEditorPage } from "@/features/admin/exercises/ExerciseEditorPage";
import { ExerciseDetailPage } from "@/features/admin/exercises/ExerciseDetailPage";
import { ExerciseImportStudioPage } from "@/features/admin/exercises/import/ExerciseImportStudioPage";
import { ExerciseImportJobDetailPage } from "@/features/admin/exercises/import/ExerciseImportJobDetailPage";
import * as adminApi from "@/features/admin/api";
import type {
  ExerciseItem,
  SkillItem,
  ExerciseImportJobItem,
  ExerciseImportRowItem,
  JobCommitEligibilityResult,
  JobCommitResult,
} from "@/features/admin/types";

// Mock API
vi.mock("@/features/admin/api", () => ({
  fetchExercise: vi.fn(),
  createExercise: vi.fn(),
  updateExercise: vi.fn(),
  publishExercise: vi.fn(),
  forkExerciseVersion: vi.fn(),
  archiveExercise: vi.fn(),
  fetchExerciseAuditLogs: vi.fn(),
  fetchSkills: vi.fn(),
  fetchExerciseImportJobs: vi.fn(),
  fetchExerciseImportJob: vi.fn(),
  fetchExerciseImportRows: vi.fn(),
  uploadExerciseImportFile: vi.fn(),
  resolveJobTaxonomy: vi.fn(),
  reviewRowTaxonomy: vi.fn(),
  detectJobDuplicates: vi.fn(),
  resolveRowDuplicate: vi.fn(),
  fetchJobCommitEligibility: vi.fn(),
  commitExerciseImportJob: vi.fn(),
  pasteExerciseImportJson: vi.fn(),
}));

const mockSkills: SkillItem[] = [
  {
    id: "skill-1",
    code: "grammar_subjonctif",
    name: "Subjonctif Présent",
    category: "grammar",
    is_active: true,
    subskills: [
      {
        id: "sub-1",
        skill_id: "skill-1",
        code: "sub_triggers",
        name: "Déclencheurs (bien que, quoique)",
      },
    ],
  },
];

const mockExercise: ExerciseItem = {
  id: "ex-100",
  title: "Exercice Subjonctif Avancé",
  prompt: "Il est indispensable que nous ___ (partir) à l'heure.",
  category: "grammar",
  level: "B2",
  difficulty: 4,
  points: 5,
  instructions: "Choisissez la bonne forme verbale.",
  passage_text: "Départ pour l'aéroport à l'aube.",
  explanation: "'Il est indispensable que' exige le subjonctif présent.",
  response_type: "single_choice",
  status: "draft",
  version: 1,
  options_payload: [
    { content: "partions", is_correct: true, rationale: "Subjonctif présent 1re personne du pluriel" },
    { content: "partons", is_correct: false, rationale: "Indicatif présent erroné" },
  ],
  skills: [
    {
      skill_id: "skill-1",
      skill_code: "grammar_subjonctif",
      skill_name: "Subjonctif Présent",
      subskill_id: "sub-1",
      subskill_name: "Déclencheurs",
      role: "primary",
      weight: 1.0,
    },
  ],
  created_at: "2026-10-17T00:00:00Z",
  updated_at: "2026-10-17T00:00:00Z",
};

const mockImportJobs: ExerciseImportJobItem[] = [
  {
    id: "job-1",
    filename: "tef_b2_drills.json",
    format: "json",
    status: "validated",
    total_rows: 10,
    valid_rows: 9,
    error_rows: 1,
    ready_rows: 8,
    committed_rows: 0,
    created_at: "2026-10-17T00:00:00Z",
    updated_at: "2026-10-17T00:00:00Z",
  },
];

const mockImportRow: ExerciseImportRowItem = {
  id: "row-1",
  job_id: "job-1",
  row_index: 1,
  status: "validated",
  raw_payload: {
    title: "Concordance des temps B2",
    prompt: "Si j'avais su, je ___ (venir).",
    level: "B2",
    category: "grammar",
    options_payload: [
      { content: "serais venu", is_correct: true, rationale: "Conditionnel passé" },
      { content: "suis venu", is_correct: false, rationale: "Passé composé incorrect" },
    ],
  },
  taxonomy_suggested_skill_id: "skill-1",
  taxonomy_suggested_subskill_id: "sub-1",
  taxonomy_confidence: 0.94,
  taxonomy_reasoning: "Détection du conditionnel passé dans l'hypothèse non réalisée.",
  taxonomy_status: "suggested",
  duplicate_status: "unique",
  is_committed: false,
  created_at: "2026-10-17T00:00:00Z",
  updated_at: "2026-10-17T00:00:00Z",
};

describe("Phase 4: Admin Exercise Studio Suite", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (adminApi.fetchSkills as any).mockResolvedValue(mockSkills);
    (adminApi.fetchExercise as any).mockResolvedValue(mockExercise);
    (adminApi.fetchExerciseAuditLogs as any).mockResolvedValue({
      items: [
        {
          id: "log-1",
          entity_type: "exercise",
          entity_id: "ex-100",
          action: "create",
          actor_email: "admin@tef.com",
          created_at: "2026-10-17T00:00:00Z",
        },
      ],
      total: 1,
    });
    (adminApi.fetchExerciseImportJobs as any).mockResolvedValue({
      items: mockImportJobs,
      total: 1,
    });
    (adminApi.fetchExerciseImportJob as any).mockResolvedValue(mockImportJobs[0]);
    (adminApi.fetchExerciseImportRows as any).mockResolvedValue({
      items: [mockImportRow],
      total: 1,
    });
    (adminApi.fetchJobCommitEligibility as any).mockResolvedValue({
      job_id: "job-1",
      total_rows: 10,
      eligible_rows: 8,
      ineligible_rows: 2,
      rows: [],
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe("ExerciseEditorPage", () => {
    it("renders Create mode with single_choice format and live preview", async () => {
      render(
        <MemoryRouter initialEntries={["/admin/exercises/new"]}>
          <Routes>
            <Route path="/admin/exercises/new" element={<ExerciseEditorPage mode="create" />} />
          </Routes>
        </MemoryRouter>
      );

      expect(screen.getAllByText("Créer un Exercice").length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText(/Format : Choix unique/i)).toBeInTheDocument();
      expect(screen.getByText("Aperçu en Direct")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Enregistrer brouillon/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Enregistrer et publier/i })).toBeInTheDocument();
    });

    it("validates that at least 2 non-empty options and exactly one correct answer are required", async () => {
      render(
        <MemoryRouter initialEntries={["/admin/exercises/new"]}>
          <Routes>
            <Route path="/admin/exercises/new" element={<ExerciseEditorPage mode="create" />} />
          </Routes>
        </MemoryRouter>
      );

      fireEvent.change(screen.getByLabelText(/Titre de l'exercice/i), {
        target: { value: "Mon Nouvel Exercice" },
      });
      fireEvent.change(screen.getByLabelText(/Énoncé \/ Question/i), {
        target: { value: "Complétez la phrase suivante." },
      });

      // Submit with empty options
      fireEvent.click(screen.getByRole("button", { name: /Enregistrer brouillon/i }));

      await waitFor(() => {
        expect(screen.getByText(/L'exercice doit comporter au moins 2 options non vides/i)).toBeInTheDocument();
      });
      expect(adminApi.createExercise).not.toHaveBeenCalled();
    });

    it("creates draft exercise and navigates upon success", async () => {
      (adminApi.createExercise as any).mockResolvedValue({
        id: "new-ex-1",
        title: "Mon Nouvel Exercice",
        status: "draft",
        version: 1,
      });

      render(
        <MemoryRouter initialEntries={["/admin/exercises/new"]}>
          <Routes>
            <Route path="/admin/exercises/new" element={<ExerciseEditorPage mode="create" />} />
          </Routes>
        </MemoryRouter>
      );

      fireEvent.change(screen.getByLabelText(/Titre de l'exercice/i), {
        target: { value: "Mon Nouvel Exercice" },
      });
      fireEvent.change(screen.getByLabelText(/Énoncé \/ Question/i), {
        target: { value: "Complétez avec le bon verbe." },
      });

      // Fill in 2 options
      const opt1 = screen.getByPlaceholderText(/Texte de l'option 1/i);
      const opt2 = screen.getByPlaceholderText(/Texte de l'option 2/i);
      fireEvent.change(opt1, { target: { value: "Option A" } });
      fireEvent.change(opt2, { target: { value: "Option B" } });

      fireEvent.click(screen.getByRole("button", { name: /Enregistrer brouillon/i }));

      await waitFor(() => {
        expect(adminApi.createExercise).toHaveBeenCalledWith(
          expect.objectContaining({
            title: "Mon Nouvel Exercice",
            prompt: "Complétez avec le bon verbe.",
            response_type: "single_choice",
            status: "draft",
            options_payload: expect.arrayContaining([
              expect.objectContaining({ content: "Option A", is_correct: true }),
              expect.objectContaining({ content: "Option B", is_correct: false }),
            ]),
          })
        );
      });
    });
  });

  describe("ExerciseDetailPage", () => {
    it("renders exercise details, answer key, taxonomy tags, and audit logs", async () => {
      render(
        <MemoryRouter initialEntries={["/admin/exercises/ex-100"]}>
          <Routes>
            <Route path="/admin/exercises/:id" element={<ExerciseDetailPage />} />
          </Routes>
        </MemoryRouter>
      );

      await waitFor(() => {
        expect(screen.getByRole("heading", { name: "Exercice Subjonctif Avancé" })).toBeInTheDocument();
      });

      expect(screen.getByText("partions")).toBeInTheDocument();
      expect(screen.getByText("Correcte")).toBeInTheDocument();
      expect(screen.getByText("partons")).toBeInTheDocument();
      expect(screen.getByText(/Subjonctif présent 1re personne du pluriel/i)).toBeInTheDocument();

      // Check taxonomy tab
      const taxonomyTab = screen.getByRole("tab", { name: /Taxonomie & Compétences/i });
      fireEvent.mouseDown(taxonomyTab, { button: 0 });
      await waitFor(() => {
        expect(screen.getByText("Subjonctif Présent")).toBeInTheDocument();
        expect(screen.getByText("(grammar_subjonctif)")).toBeInTheDocument();
      });

      // Check audit tab
      const auditTab = screen.getByRole("tab", { name: /Journal d'Audit/i });
      fireEvent.mouseDown(auditTab, { button: 0 });
      await waitFor(() => {
        expect(screen.getByText(/admin@tef\.com/i)).toBeInTheDocument();
      });
    });

    it("triggers publish and fork actions cleanly", async () => {
      (adminApi.publishExercise as any).mockResolvedValue({ version: 1, status: "published" });
      (adminApi.forkExerciseVersion as any).mockResolvedValue({ version: 2, status: "draft" });

      render(
        <MemoryRouter initialEntries={["/admin/exercises/ex-100"]}>
          <Routes>
            <Route path="/admin/exercises/:id" element={<ExerciseDetailPage />} />
          </Routes>
        </MemoryRouter>
      );

      await waitFor(() => {
        expect(screen.getByRole("heading", { name: "Exercice Subjonctif Avancé" })).toBeInTheDocument();
      });

      fireEvent.click(screen.getByRole("button", { name: /Publier/i }));
      await waitFor(() => {
        expect(adminApi.publishExercise).toHaveBeenCalledWith("ex-100");
      });

      fireEvent.click(screen.getByRole("button", { name: /Dupliquer \/ Versionner/i }));
      await waitFor(() => {
        expect(adminApi.forkExerciseVersion).toHaveBeenCalledWith("ex-100");
      });
    });
  });

  describe("Mass Import Studio & Job Inspection", () => {
    it("renders import studio with file upload dropzone and existing jobs", async () => {
      render(
        <MemoryRouter initialEntries={["/admin/exercises/import"]}>
          <Routes>
            <Route path="/admin/exercises/import" element={<ExerciseImportStudioPage />} />
          </Routes>
        </MemoryRouter>
      );

      await waitFor(() => {
        expect(screen.getByText("tef_b2_drills.json")).toBeInTheDocument();
      });

      expect(screen.getByText(/Glissez-déposez un fichier JSON ou CSV ici/i)).toBeInTheDocument();
      expect(screen.getByText("Inspecter")).toBeInTheDocument();
    });

    it("supports switching to 'Coller du JSON' mode, inserting example template, and submitting", async () => {
      (adminApi.pasteExerciseImportJson as any).mockResolvedValue({
        id: "job-pasted",
        file_name: "pasted_exercises.json",
        file_format: "json",
        status: "staged",
        total_rows: 1,
        valid_rows: 1,
        invalid_rows: 0,
      });

      render(
        <MemoryRouter initialEntries={["/admin/exercises/import"]}>
          <Routes>
            <Route path="/admin/exercises/import" element={<ExerciseImportStudioPage />} />
          </Routes>
        </MemoryRouter>
      );

      // Switch to Paste JSON mode
      const pasteModeBtn = screen.getByRole("button", { name: /Coller du JSON/i });
      fireEvent.click(pasteModeBtn);

      const textarea = screen.getByLabelText(/Contenu JSON des Exercices/i);
      expect(textarea).toBeInTheDocument();

      // Click "Insérer un exemple"
      const insertTemplateBtn = screen.getByRole("button", { name: /Insérer un exemple/i });
      fireEvent.click(insertTemplateBtn);

      expect((textarea as HTMLTextAreaElement).value).toContain("tef.exercise.import.v1");

      // Submit pasted json
      const submitBtn = screen.getByRole("button", { name: /Analyser et importer le JSON/i });
      fireEvent.click(submitBtn);

      await waitFor(() => {
        expect(adminApi.pasteExerciseImportJson).toHaveBeenCalledWith(
          expect.objectContaining({
            json_content: expect.stringContaining("tef.exercise.import.v1"),
            filename: "exercices_colles.json",
          })
        );
      });
    });

    it("renders job detail page with staging metrics and pipeline actions", async () => {
      render(
        <MemoryRouter initialEntries={["/admin/exercises/import/jobs/job-1"]}>
          <Routes>
            <Route path="/admin/exercises/import/jobs/:jobId" element={<ExerciseImportJobDetailPage />} />
          </Routes>
        </MemoryRouter>
      );

      await waitFor(() => {
        expect(screen.getByText(/Concordance des temps B2/i)).toBeInTheDocument();
      });

      expect(screen.getByText("Vérifier la taxonomie (IA)")).toBeInTheDocument();
      expect(screen.getByText("Détecter les doublons")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Valider et Importer le Lot" })).toBeInTheDocument();
    });

    it("opens row review dialog and accepts AI taxonomy suggestion", async () => {
      (adminApi.reviewRowTaxonomy as any).mockResolvedValue({
        ...mockImportRow,
        taxonomy_status: "verified",
      });

      render(
        <MemoryRouter initialEntries={["/admin/exercises/import/jobs/job-1"]}>
          <Routes>
            <Route path="/admin/exercises/import/jobs/:jobId" element={<ExerciseImportJobDetailPage />} />
          </Routes>
        </MemoryRouter>
      );

      await waitFor(() => {
        expect(screen.getByText("Examiner")).toBeInTheDocument();
      });

      fireEvent.click(screen.getByText("Examiner"));

      await waitFor(() => {
        expect(screen.getByText(/Examen de la Ligne #1/i)).toBeInTheDocument();
      });

      expect(screen.getByText(/Détection du conditionnel passé dans l'hypothèse/i)).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: /Accepter la suggestion/i }));

      await waitFor(() => {
        expect(adminApi.reviewRowTaxonomy).toHaveBeenCalledWith("row-1", {
          action: "accept",
          skill_id: undefined,
          subskill_id: undefined,
        });
      });
    });

    it("opens batch commit modal and executes safe batch commit", async () => {
      (adminApi.commitExerciseImportJob as any).mockResolvedValue({
        job_id: "job-1",
        committed_count: 8,
        created_exercises: [
          { id: "new-ex-1", title: "Concordance des temps B2", status: "draft" },
        ],
      });

      render(
        <MemoryRouter initialEntries={["/admin/exercises/import/jobs/job-1"]}>
          <Routes>
            <Route path="/admin/exercises/import/jobs/:jobId" element={<ExerciseImportJobDetailPage />} />
          </Routes>
        </MemoryRouter>
      );

      await waitFor(() => {
        expect(screen.getByRole("button", { name: "Valider et Importer le Lot" })).toBeInTheDocument();
      });

      fireEvent.click(screen.getByRole("button", { name: "Valider et Importer le Lot" }));

      await waitFor(() => {
        expect(screen.getByText(/Validation et Commit du Lot/i)).toBeInTheDocument();
      });

      expect(screen.getAllByText("8").length).toBeGreaterThanOrEqual(1); // eligible count
      expect(screen.getByText("2")).toBeInTheDocument(); // ineligible count

      // Check confirmation checkbox
      const checkbox = screen.getByRole("checkbox");
      fireEvent.click(checkbox);

      // Execute commit
      const executeBtn = screen.getByRole("button", { name: /Exécuter le commit \(8\)/i });
      fireEvent.click(executeBtn);

      await waitFor(() => {
        expect(adminApi.commitExerciseImportJob).toHaveBeenCalledWith("job-1", {});
        expect(screen.getByText(/Importation terminée avec succès !/i)).toBeInTheDocument();
        expect(screen.getByText(/8 exercice\(s\) ont été créés avec le statut/i)).toBeInTheDocument();
      });
    });
  });
});
