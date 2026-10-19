import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { UnifiedStagedQuestionsTable } from "@/features/admin/exercises/import/UnifiedStagedQuestionsTable";
import * as adminApi from "@/features/admin/api";
import type { ExerciseImportJobItem, ExerciseImportRowItem } from "@/features/admin/types";

vi.mock("@/features/admin/api", () => ({
  fetchAllExerciseImportRows: vi.fn(),
  fetchExerciseImportJobs: vi.fn(),
  fetchSkills: vi.fn(),
  commitArbitraryExerciseImportRows: vi.fn(),
  reviewRowTaxonomy: vi.fn(),
  resolveRowDuplicate: vi.fn(),
  deleteExerciseImportRow: vi.fn(),
  deleteExerciseImportRowsBatch: vi.fn(),
}));

const mockJobs: ExerciseImportJobItem[] = [
  {
    id: "job-1",
    filename: "import_batch_1.json",
    file_format: "json",
    status: "staged",
    schema_version: "tef.exercise.import.v1",
    total_rows: 2,
    valid_rows: 2,
    invalid_rows: 0,
    committed_rows: 0,
    created_at: "2026-10-17T01:00:00Z",
    updated_at: "2026-10-17T01:00:00Z",
  },
  {
    id: "job-2",
    filename: "import_batch_2.csv",
    file_format: "csv",
    status: "staged",
    schema_version: "tef.exercise.import.v1",
    total_rows: 1,
    valid_rows: 1,
    invalid_rows: 0,
    committed_rows: 0,
    created_at: "2026-10-17T02:00:00Z",
    updated_at: "2026-10-17T02:00:00Z",
  },
];

const mockRows: ExerciseImportRowItem[] = [
  {
    id: "row-1",
    job_id: "job-1",
    job_filename: "import_batch_1.json",
    row_number: 1,
    validation_status: "valid",
    validation_errors: [],
    taxonomy_status: "unverified",
    is_human_reviewed: false,
    duplicate_status: "unique",
    commit_status: "uncommitted",
    raw_payload: {
      title: "Exercice Subjonctif Lot 1",
      prompt: "Bien qu'il pleuve, nous sortons.",
      category: "grammar",
      level: "B2",
      options: [
        { content: "pleuve", is_correct: true },
        { content: "pleut", is_correct: false },
      ],
    },
    created_at: "2026-10-17T01:00:00Z",
    updated_at: "2026-10-17T01:00:00Z",
  },
  {
    id: "row-2",
    job_id: "job-1",
    job_filename: "import_batch_1.json",
    row_number: 2,
    validation_status: "invalid",
    validation_errors: [{ message: "Format JSON invalide" }],
    taxonomy_status: "unverified",
    is_human_reviewed: false,
    duplicate_status: "unique",
    commit_status: "uncommitted",
    raw_payload: {
      title: "Exercice Invalide Lot 1",
      prompt: "Phrase incomplète",
      category: "vocabulary",
      level: "B1",
    },
    created_at: "2026-10-17T01:01:00Z",
    updated_at: "2026-10-17T01:01:00Z",
  },
  {
    id: "row-3",
    job_id: "job-2",
    job_filename: "import_batch_2.csv",
    row_number: 1,
    validation_status: "valid",
    validation_errors: [],
    taxonomy_status: "ai_suggested_high",
    is_human_reviewed: true,
    duplicate_status: "unique",
    commit_status: "uncommitted",
    raw_payload: {
      title: "Exercice Lecture Lot 2",
      prompt: "Lisez le texte et répondez.",
      category: "reading",
      level: "C1",
      options: [
        { content: "Option A", is_correct: true },
        { content: "Option B", is_correct: false },
      ],
    },
    created_at: "2026-10-17T02:00:00Z",
    updated_at: "2026-10-17T02:00:00Z",
  },
];

describe("UnifiedStagedQuestionsTable", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (adminApi.fetchAllExerciseImportRows as any).mockResolvedValue({
      items: mockRows,
      total: mockRows.length,
    });
    (adminApi.fetchExerciseImportJobs as any).mockResolvedValue({
      items: mockJobs,
      total: mockJobs.length,
    });
    (adminApi.fetchSkills as any).mockResolvedValue([]);
  });

  it("renders all rows from multiple lots in a single shadcn Table", async () => {
    render(
      <MemoryRouter>
        <UnifiedStagedQuestionsTable />
      </MemoryRouter>
    );

    // Verify metrics cards
    await waitFor(() => {
      expect(screen.getByText("Total Staging")).toBeInTheDocument();
    });

    // Verify all rows from different lots appear in the same table
    expect(screen.getByText("Exercice Subjonctif Lot 1")).toBeInTheDocument();
    expect(screen.getByText("Exercice Invalide Lot 1")).toBeInTheDocument();
    expect(screen.getByText("Exercice Lecture Lot 2")).toBeInTheDocument();

    // Verify lot badges
    expect(screen.getAllByText("import_batch_1.json").length).toBeGreaterThan(0);
    expect(screen.getAllByText("import_batch_2.csv").length).toBeGreaterThan(0);

    // Verify shadcn table headers
    expect(screen.getByText("Lot d'origine")).toBeInTheDocument();
    expect(screen.getByText("Titre & Énoncé")).toBeInTheDocument();
    expect(screen.getByText("Domaine & Niveau")).toBeInTheDocument();
  });

  it("filters rows when selecting a specific lot from the dropdown", async () => {
    render(
      <MemoryRouter>
        <UnifiedStagedQuestionsTable />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Exercice Subjonctif Lot 1")).toBeInTheDocument();
    });

    // Select lot 2 in dropdown
    const select = screen.getByTitle("Filtrer par Lot d'import");
    fireEvent.change(select, { target: { value: "job-2" } });

    // Only lot 2 row should remain
    expect(screen.getByText("Exercice Lecture Lot 2")).toBeInTheDocument();
    expect(screen.queryByText("Exercice Subjonctif Lot 1")).not.toBeInTheDocument();
  });

  it("opens preview modal when clicking Aperçu", async () => {
    render(
      <MemoryRouter>
        <UnifiedStagedQuestionsTable />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Exercice Subjonctif Lot 1")).toBeInTheDocument();
    });

    const previewButtons = screen.getAllByRole("button", { name: /Aperçu/i });
    fireEvent.click(previewButtons[0]);

    await waitFor(() => {
      expect(screen.getByText(/Aperçu de la Question/i)).toBeInTheDocument();
      expect(screen.getAllByText("Bien qu'il pleuve, nous sortons.").length).toBeGreaterThanOrEqual(2);
    });
  });

  it("allows selecting rows and executing batch commit", async () => {
    (adminApi.commitArbitraryExerciseImportRows as any).mockResolvedValue({
      total_processed: 1,
      committed_count: 1,
      skipped_count: 0,
      failed_count: 0,
      already_committed_count: 0,
      outcomes: [],
    });

    render(
      <MemoryRouter>
        <UnifiedStagedQuestionsTable />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Exercice Subjonctif Lot 1")).toBeInTheDocument();
    });

    // Click commit ready questions
    const commitBtn = screen.getByRole("button", { name: /Commettre les prêtes/i });
    fireEvent.click(commitBtn);

    // Modal opens
    await waitFor(() => {
      expect(screen.getByText(/Validation et Importation dans la Bibliothèque/i)).toBeInTheDocument();
    });

    // Confirm commit
    const confirmBtn = screen.getByRole("button", { name: /Confirmer et Importer/i });
    fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(adminApi.commitArbitraryExerciseImportRows).toHaveBeenCalledWith(["row-1", "row-3"]);
    });
  });

  it("opens confirmation dialog and deletes a single staged row", async () => {
    (adminApi.deleteExerciseImportRow as any).mockResolvedValue({
      message: "Question supprimée du staging avec succès.",
      row_id: "row-1",
      parent_job_deleted: false,
      remaining_rows_in_job: 1,
    });

    render(
      <MemoryRouter>
        <UnifiedStagedQuestionsTable />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Exercice Subjonctif Lot 1")).toBeInTheDocument();
    });

    // Click trash button on row 1
    const deleteButtons = screen.getAllByTitle("Supprimer cette question du staging");
    fireEvent.click(deleteButtons[0]);

    // Modal opens
    await waitFor(() => {
      expect(screen.getByText(/Supprimer la question #1/i)).toBeInTheDocument();
    });

    // Click confirm delete
    const confirmDeleteBtn = screen.getByRole("button", { name: /Supprimer définitivement/i });
    fireEvent.click(confirmDeleteBtn);

    await waitFor(() => {
      expect(adminApi.deleteExerciseImportRow).toHaveBeenCalledWith("row-1");
      expect(screen.queryByText("Exercice Subjonctif Lot 1")).not.toBeInTheDocument();
    });
  });

  it("opens confirmation dialog and executes batch deletion of selected rows", async () => {
    (adminApi.deleteExerciseImportRowsBatch as any).mockResolvedValue({
      message: "2 question(s) supprimée(s) du staging.",
      deleted_count: 2,
      deleted_row_ids: ["row-1", "row-2"],
      auto_deleted_jobs: [],
    });

    render(
      <MemoryRouter>
        <UnifiedStagedQuestionsTable />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Exercice Subjonctif Lot 1")).toBeInTheDocument();
    });

    // Select row 1 and row 2 checkboxes
    const checkboxes = screen.getAllByRole("checkbox");
    // checkboxes[0] is select all, checkboxes[1] is row 1, checkboxes[2] is row 2
    fireEvent.click(checkboxes[1]);
    fireEvent.click(checkboxes[2]);

    // Click batch delete button in selection bar
    const batchDeleteBtn = screen.getByRole("button", { name: /Supprimer la sélection \(2\)/i });
    fireEvent.click(batchDeleteBtn);

    // Modal opens
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Supprimer la sélection \(2\)/i })).toBeInTheDocument();
    });

    // Click confirm in modal
    const confirmBatchBtn = screen.getByRole("button", { name: /Supprimer 2 question\(s\)/i });
    fireEvent.click(confirmBatchBtn);

    await waitFor(() => {
      expect(adminApi.deleteExerciseImportRowsBatch).toHaveBeenCalledWith(["row-1", "row-2"]);
      expect(screen.queryByText("Exercice Subjonctif Lot 1")).not.toBeInTheDocument();
      expect(screen.queryByText("Exercice Invalide Lot 1")).not.toBeInTheDocument();
    });
  });
});

