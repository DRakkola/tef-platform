import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { AIJobsPage } from "@/features/admin/ai-jobs/AIJobsPage";
import {
  listAIJobs,
  manageAIJob,
  type AIJob,
} from "@/features/admin/ai-jobs/api";

vi.mock("@/features/admin/AdminLayout", () => ({
  AdminLayout: ({ children }: { children: ReactNode }) => (
    <main>{children}</main>
  ),
}));
vi.mock("@/features/admin/ai-jobs/api", () => ({
  listAIJobs: vi.fn(),
  manageAIJob: vi.fn(),
}));

it("shows different job types and confirms retry before requesting it", async () => {
  const audioJob: AIJob = {
    id: "b0f7fe7b-a0c4-4779-b49f-e2c83e212100",
    kind: "listening_audio",
    status: "failed",
    title: "Train en retard",
    target_id: "ece3f50e-f746-43a4-a87c-cc6597df0124",
    created_at: "2026-12-03T10:24:00Z",
    updated_at: "2026-12-03T10:25:00Z",
    started_at: "2026-12-03T10:24:10Z",
    completed_at: "2026-12-03T10:25:00Z",
    error: "Gemini limite les demandes de génération audio.",
    can_cancel: false,
    can_retry: true,
  };
  const writingJob: AIJob = {
    ...audioJob,
    id: "c1b53a8a-197a-47e9-9885-5ba703488471",
    kind: "writing_feedback",
    title: "Correction écrite",
    status: "running",
    error: null,
    can_retry: false,
  };
  vi.mocked(listAIJobs).mockResolvedValue({
    items: [audioJob, writingJob],
    total: 2,
    page: 1,
    page_size: 15,
  });
  vi.mocked(manageAIJob).mockResolvedValue({
    id: audioJob.id,
    status: "queued",
    error_message: null,
  });
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <AIJobsPage />
      </QueryClientProvider>
    </MemoryRouter>,
  );

  expect(
    await screen.findByRole("heading", { name: "Train en retard" }),
  ).toBeTruthy();
  expect(
    screen.getByRole("heading", { name: "Correction écrite" }),
  ).toBeTruthy();
  expect(screen.getByText(audioJob.error!)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Relancer" }));
  expect(manageAIJob).not.toHaveBeenCalled();
  fireEvent.click(
    within(screen.getByRole("alertdialog")).getByRole("button", {
      name: "Relancer",
    }),
  );
  expect(await screen.findByText("Tâche relancée.")).toBeTruthy();
  expect(manageAIJob).toHaveBeenCalledWith(audioJob, "retry");
});
