import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { WritingSubmissionsPage } from "@/features/writing/WritingSubmissionsPage";

function showTasks(data: unknown, status = 200) {
  vi.spyOn(globalThis, "fetch").mockImplementation(
    async (input) =>
      new Response(
        JSON.stringify(
          String(input).includes("/writing/tasks")
            ? data
            : { items: [], total: 0 },
        ),
        { status, headers: { "Content-Type": "application/json" } },
      ),
  );
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/writing"]}>
        <WritingSubmissionsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
describe("Student writing catalog", () => {
  it("shows an honest empty account without inventing corrections", async () => {
    showTasks([]);
    expect(
      await screen.findByText("Aucun sujet disponible pour le moment"),
    ).toBeInTheDocument();
    expect(screen.queryByText("Niveau estimé :")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Rapport complet" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Retrouver mes activités et retours" }),
    ).toHaveAttribute("href", "/progress?modality=writing");
  });
  it("opens the real published task and explains when the timer starts", async () => {
    showTasks([
      {
        id: "11111111-1111-4111-8111-111111111111",
        title: "Défendre une initiative locale",
        task_type: "section_b",
        min_words: 200,
        max_words: 250,
        duration_minutes: 35,
        target_level: "B2",
      },
    ]);
    expect(
      await screen.findByText("Défendre une initiative locale"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Ouvrir l’espace d’écriture" }),
    ).toHaveAttribute(
      "href",
      "/writing/tasks/11111111-1111-4111-8111-111111111111",
    );
    expect(
      screen.getByText(/démarre ou reprend une tentative chronométrée/),
    ).toBeInTheDocument();
    expect(
      vi
        .mocked(fetch)
        .mock.calls.some(([input]) =>
          String(input).includes("/writing/tasks?page=1&page_size=20"),
        ),
    ).toBe(true);
  });
  it("offers retry after an unavailable or invalid response", async () => {
    showTasks({ detail: "Unavailable" }, 503);
    expect(
      await screen.findByText(
        "Les sujets d’écriture n’ont pas pu être chargés.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Réessayer" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Aucun sujet disponible pour le moment"),
    ).not.toBeInTheDocument();
  });
});
