/**
 * Tests for the Admin Exercise Studio & AI Mass Question Generation Workflow.
 * 
 * Verifies:
 * - Rendering of "Génération IA en masse" and primary "Créer un exercice" link
 * - Removal of legacy "Create Drill" inline form modal
 * - Mass question generation modal presentation with canonical skill taxonomy, domain badges, and subskills balancing
 * - CEFR progression range and question count configuration
 * - AI batch generation trigger with structured payload
 * - Result presentation with generated questions preview, distractor rationales, model metadata
 * - Staged job link integration into the Mass Import Studio (/admin/exercises/import/jobs/:id)
 * - JSON clipboard export
 */

import React from "react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { ExercisesListPage } from "@/features/admin/ExercisesListPage";
import * as adminApi from "@/features/admin/api";
import type { SkillItem, ExerciseItem, AIBatchQuestionGenerationResponse } from "@/features/admin/types";

// Mock admin API functions
vi.mock("@/features/admin/api", () => ({
  fetchExercises: vi.fn(),
  fetchSkills: vi.fn(),
  publishExercise: vi.fn(),
  forkExerciseVersion: vi.fn(),
  archiveExercise: vi.fn(),
  generateExerciseBatch: vi.fn(),
  fetchExerciseImportJobs: vi.fn().mockResolvedValue({ items: [], total: 0 }),
}));

const mockSkills: SkillItem[] = [
  {
    id: "skill-grammar-1",
    code: "grammar_subjonctif",
    name: "Subjonctif Présent",
    category: "grammar",
    domain: "grammar",
    is_active: true,
    subskills: [
      {
        id: "sub-1",
        skill_id: "skill-grammar-1",
        code: "sub_triggers",
        name: "Déclencheurs (bien que, quoique)",
      },
    ],
  },
  {
    id: "skill-vocab-1",
    code: "vocab_connectors",
    name: "Connecteurs Logiques",
    category: "vocabulary",
    domain: "vocabulary",
    is_active: true,
    subskills: [],
  },
];

const mockExercises: ExerciseItem[] = [
  {
    id: "ex-1",
    title: "Drill Subjonctif 1",
    prompt: "Il faut que tu ___ (venir).",
    category: "grammar",
    level: "B2",
    difficulty: 3,
    points: 5,
    options_payload: [
      { content: "viennes", is_correct: true, rationale: "Forme correcte du subjonctif" },
      { content: "viens", is_correct: false, rationale: "Présent de l'indicatif incorrect" },
    ],
    status: "published",
    version: 1,
    created_at: "2026-10-16T00:00:00Z",
    updated_at: "2026-10-16T00:00:00Z",
  },
];

const mockBatchResponse: AIBatchQuestionGenerationResponse = {
  prompt_preview: "Génère un lot de 2 exercices...",
  import_payload: {
    schema_version: "tef.exercise.import.v1",
    metadata: {
      source: "gemini_batch_generator",
      target_cert: "TEF Canada",
      primary_skill: "grammar_subjonctif",
    },
    exercises: [
      {
        title: "Subjonctif après 'bien que'",
        instructions: "Lisez la phrase et choisissez la forme verbale correcte.",
        passage_text: "Contexte B1 : Bien qu'il fasse un temps pluvieux à Montréal...",
        prompt: "Bien qu'il ___ froid, les enfants jouent dehors.",
        explanation: "La locution conjonctive 'bien que' est obligatoirement suivie du subjonctif.",
        category: "grammar",
        level: "B1",
        difficulty: 3,
        response_type: "single_choice",
        options: [
          { content: "fasse", is_correct: true, rationale: "Subjonctif présent requis après 'bien que'." },
          { content: "fait", is_correct: false, rationale: "Indicatif présent incorrect." },
        ],
        taxonomy: {
          primary_skill: "grammar_subjonctif",
          subskill: "sub_triggers",
        },
      },
      {
        title: "Subjonctif après 'quoique'",
        instructions: "Complétez la proposition subordonnée concessive.",
        passage_text: "Contexte B2 : Quoiqu'elle éprouve de la lassitude...",
        prompt: "Quoiqu'elle ___ fatiguée, elle continue.",
        explanation: "La conjonction 'quoique' introduit toujours le mode subjonctif.",
        category: "grammar",
        level: "B2",
        difficulty: 3,
        response_type: "single_choice",
        options: [
          { content: "soit", is_correct: true, rationale: "Subjonctif présent requis." },
          { content: "est", is_correct: false, rationale: "Indicatif incorrect." },
        ],
        taxonomy: {
          primary_skill: "grammar_subjonctif",
          subskill: "sub_triggers",
        },
      },
    ],
  },
  staged_job_id: "00000000-0000-0000-0000-000000000001",
  total_generated: 2,
  metadata: {
    model: "gemini-3.8-flash",
    prompt_template_version: "v1.2-batch-questions",
    latency_ms: 520,
    is_simulation: false,
    validation_warnings: [],
  },
};

describe("Admin Exercise Studio & AI Mass Generation Workflow", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (adminApi.fetchExercises as any).mockResolvedValue({
      items: mockExercises,
      total: 1,
    });
    (adminApi.fetchSkills as any).mockResolvedValue(mockSkills);

    // Mock clipboard API
    Object.assign(navigator, {
      clipboard: {
        writeText: vi.fn().mockImplementation(() => Promise.resolve()),
      },
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders the exercise list with 'Génération IA en masse' and unified 'Créer un exercice' link", async () => {
    render(
      <MemoryRouter>
        <ExercisesListPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Drill Exercises (1)")).toBeInTheDocument();
    });

    // Verify presence of updated action buttons
    expect(screen.getByText("Génération IA en masse")).toBeInTheDocument();
    expect(screen.getByText("Créer un exercice")).toBeInTheDocument();
    expect(screen.getByText("Importer un lot")).toBeInTheDocument();

    // Verify legacy "Create Drill" button is completely removed
    expect(screen.queryByText("Create Drill")).not.toBeInTheDocument();
    expect(screen.queryByText("Éditeur Studio")).not.toBeInTheDocument();

    // Verify unified "Créer un exercice" links to /admin/exercises/new
    const createBtn = screen.getByRole("link", { name: /Créer un exercice/i });
    expect(createBtn).toHaveAttribute("href", "/admin/exercises/new");
  });

  it("opens the AI mass generation modal with canonical skills, domain badges, and subskills balancing", async () => {
    render(
      <MemoryRouter>
        <ExercisesListPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Génération IA en masse")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Génération IA en masse"));

    expect(screen.getByText("Génération IA de questions en masse")).toBeInTheDocument();
    expect(
      screen.getByText(/Générez jusqu'à 20 questions à choix unique alignées sur le format officiel TEF Canada/i)
    ).toBeInTheDocument();
    expect(screen.getByText("single_choice (4 options)")).toBeInTheDocument();

    // Verify canonical skills dropdown options with unified domain
    expect(screen.getByText("Subjonctif Présent (grammar_subjonctif) — grammar")).toBeInTheDocument();
    expect(screen.getByText("Connecteurs Logiques (vocab_connectors) — vocabulary")).toBeInTheDocument();

    // Verify subskills balancing checkbox
    expect(screen.getByLabelText(/Équilibrer la génération sur les sous-compétences/i)).toBeInTheDocument();

    // Verify auto-stage checkbox
    expect(
      screen.getByLabelText(/Intégrer automatiquement dans le Studio d'importation/i)
    ).toBeInTheDocument();
  });

  it("submits AI batch generation request and displays generated questions and staged job link", async () => {
    (adminApi.generateExerciseBatch as any).mockResolvedValue(mockBatchResponse);

    render(
      <MemoryRouter>
        <ExercisesListPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Génération IA en masse")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Génération IA en masse"));

    // Select skill
    const skillSelect = screen.getByLabelText(/Compétence Canonique/i);
    fireEvent.change(skillSelect, { target: { value: "skill-grammar-1" } });

    // Verify domain badge displays
    await waitFor(() => {
      expect(screen.getByText("1 sous-compétence(s) disponible(s)")).toBeInTheDocument();
    });

    // Toggle subskills
    const subskillsCheckbox = screen.getByLabelText(/Équilibrer la génération sur les sous-compétences/i);
    fireEvent.click(subskillsCheckbox);

    // Adjust question count
    const countInput = screen.getByLabelText(/Nombre de questions/i);
    fireEvent.change(countInput, { target: { value: "2" } });

    // Submit batch generation
    const generateBtn = screen.getByRole("button", { name: /Générer les questions/i });
    fireEvent.click(generateBtn);

    await waitFor(() => {
      expect(adminApi.generateExerciseBatch).toHaveBeenCalledWith(
        expect.objectContaining({
          skill_id: "skill-grammar-1",
          number_of_questions: 2,
          generate_for_subskills: true,
          auto_stage: true,
        })
      );
    });

    // Results view should be rendered
    await waitFor(() => {
      expect(screen.getByText("Génération réussie : 2 questions créées")).toBeInTheDocument();
    });

    // Metadata should be displayed
    expect(screen.getByText(/Modèle: gemini-3.8-flash/i)).toBeInTheDocument();
    expect(screen.getByText(/Latence: 520ms/i)).toBeInTheDocument();

    // 1-Click link to staged job
    const inspectJobLink = screen.getByRole("link", { name: /Inspecter le lot \(00000000\.\.\.\)/i });
    expect(inspectJobLink).toBeInTheDocument();
    expect(inspectJobLink).toHaveAttribute("href", "/admin/exercises/import/jobs/00000000-0000-0000-0000-000000000001");

    // Preview of questions with complete components (instructions, stimulus, prompt, options, rationales, explanation)
    expect(screen.getByText("Question #1")).toBeInTheDocument();
    expect(screen.getByText("Subjonctif après 'bien que'")).toBeInTheDocument();
    expect(screen.getByText("Lisez la phrase et choisissez la forme verbale correcte.")).toBeInTheDocument();
    expect(screen.getByText("Contexte B1 : Bien qu'il fasse un temps pluvieux à Montréal...")).toBeInTheDocument();
    expect(screen.getByText("Bien qu'il ___ froid, les enfants jouent dehors.")).toBeInTheDocument();
    expect(screen.getByText("Subjonctif présent requis après 'bien que'.")).toBeInTheDocument();
    expect(screen.getByText(/La locution conjonctive 'bien que' est obligatoirement suivie du subjonctif/i)).toBeInTheDocument();

    expect(screen.getByText("Question #2")).toBeInTheDocument();
    expect(screen.getByText("Subjonctif après 'quoique'")).toBeInTheDocument();
    expect(screen.getByText("Complétez la proposition subordonnée concessive.")).toBeInTheDocument();
    expect(screen.getByText("Contexte B2 : Quoiqu'elle éprouve de la lassitude...")).toBeInTheDocument();
    expect(screen.getByText("Quoiqu'elle ___ fatiguée, elle continue.")).toBeInTheDocument();

    // Copy JSON button
    const copyBtn = screen.getByRole("button", { name: /Copier le JSON brut/i });
    fireEvent.click(copyBtn);
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
      JSON.stringify(mockBatchResponse.import_payload, null, 2)
    );
  });

  it("supports selecting specific subskills and passes subskill_ids in the request", async () => {
    (adminApi.generateExerciseBatch as any).mockResolvedValue(mockBatchResponse);

    render(
      <MemoryRouter>
        <ExercisesListPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Génération IA en masse")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Génération IA en masse"));

    // Select skill with subskills
    const skillSelect = screen.getByLabelText(/Compétence Canonique/i);
    fireEvent.change(skillSelect, { target: { value: "skill-grammar-1" } });

    // Check "Équilibrer la génération sur les sous-compétences"
    const subskillsCheckbox = screen.getByLabelText(/Équilibrer la génération sur les sous-compétences/i);
    fireEvent.click(subskillsCheckbox);

    // Switch to "Sélectionner des sous-compétences spécifiques"
    const specificRadio = screen.getByLabelText(/Sélectionner des sous-compétences spécifiques/i);
    fireEvent.click(specificRadio);

    // Check that subskill checkbox appears and is checked
    expect(screen.getByText("Déclencheurs (bien que, quoique)")).toBeInTheDocument();
    expect(screen.getByText("1 sur 1 sous-compétence(s) sélectionnée(s)")).toBeInTheDocument();

    // Submit batch generation
    const generateBtn = screen.getByRole("button", { name: /Générer les questions/i });
    fireEvent.click(generateBtn);

    await waitFor(() => {
      expect(adminApi.generateExerciseBatch).toHaveBeenCalledWith(
        expect.objectContaining({
          skill_id: "skill-grammar-1",
          generate_for_subskills: true,
          subskill_ids: ["sub-1"],
        })
      );
    });
  });

  it("disables generate button when specific subskills mode is selected but no subskills are checked", async () => {
    render(
      <MemoryRouter>
        <ExercisesListPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Génération IA en masse")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Génération IA en masse"));

    // Select skill
    const skillSelect = screen.getByLabelText(/Compétence Canonique/i);
    fireEvent.change(skillSelect, { target: { value: "skill-grammar-1" } });

    // Enable subskills balancing
    const subskillsCheckbox = screen.getByLabelText(/Équilibrer la génération sur les sous-compétences/i);
    fireEvent.click(subskillsCheckbox);

    // Switch to specific subskills mode
    const specificRadio = screen.getByLabelText(/Sélectionner des sous-compétences spécifiques/i);
    fireEvent.click(specificRadio);

    // Click "Tout désélectionner"
    const deselectAllBtn = screen.getByRole("button", { name: /Tout désélectionner/i });
    fireEvent.click(deselectAllBtn);

    // Warning message should be shown and generate button disabled
    expect(screen.getByText(/Veuillez sélectionner au moins une sous-compétence/i)).toBeInTheDocument();
    const generateBtn = screen.getByRole("button", { name: /Générer les questions/i });
    expect(generateBtn).toBeDisabled();
  });
});
