import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { QuestionsListPage } from "@/features/admin/QuestionsListPage";
import * as api from "@/features/admin/api";
import * as skills from "@/features/admin/skills/api";
import type { QuestionItem } from "@/features/admin/types";

vi.mock("@/features/admin/AdminLayout", () => ({
  AdminLayout: ({ children }: { children: React.ReactNode }) => (
    <main>{children}</main>
  ),
}));
vi.mock("@/features/admin/questions/BulkImportModal", () => ({
  BulkImportModal: () => null,
}));
vi.mock("@/features/admin/questions/QuestionQuickPreviewModal", () => ({
  QuestionQuickPreviewModal: () => null,
}));
vi.mock("@/features/admin/questions/QuestionSheetGuideModal", () => ({
  QuestionSheetGuideModal: () => null,
}));
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("sends the chosen modality and ignores an older response after switching filters", async () => {
  let resolveOld!: (value: { items: QuestionItem[]; total: number }) => void;
  vi.spyOn(skills, "fetchTaskTypes").mockResolvedValue([]);
  const fetch = vi.spyOn(api, "fetchQuestions").mockImplementation((params) =>
    params?.modality === "listening"
      ? Promise.resolve({ items: [], total: 0 })
      : new Promise((resolve) => {
          resolveOld = resolve;
        }),
  );
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <QuestionsListPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: "Écoute · CO" }));
  await waitFor(() =>
    expect(fetch).toHaveBeenLastCalledWith(
      expect.objectContaining({
        modality: "listening",
        page: 1,
        task_type_id: undefined,
      }),
    ),
  );
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Écoute · CO" })).toHaveAttribute(
      "aria-pressed",
      "true",
    ),
  );
  resolveOld({
    items: [
      {
        id: "stale",
        prompt: "STALE_READING_RESPONSE",
        options: [],
        status: "draft",
        level: "B2",
        version: 1,
      } as unknown as QuestionItem,
    ],
    total: 1,
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(screen.queryByText("STALE_READING_RESPONSE")).not.toBeInTheDocument();
  client.clear();
});
