import {
  render,
  screen,
  cleanup,
  fireEvent,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import type { ReactNode } from "react";
import { beforeEach, afterEach, describe, it, expect, vi } from "vitest";
import { AdminDiagnosticPage } from "@/features/admin/diagnostic/AdminDiagnosticPage";

vi.mock("@/features/admin/AdminLayout", () => ({
  AdminLayout: ({ children }: { children: ReactNode }) => (
    <main>{children}</main>
  ),
}));
const settings = {
  title: "Diagnostic de lecture",
  description: "Un premier repère",
  min_items: 10,
  max_items: 15,
};
const definition = {
  id: "diagnostic-1",
  title: settings.title,
  description: settings.description,
  status: "draft",
  is_published: false,
  updated_at: "2026-11-21T10:00:00Z",
  adaptive_config: { min_items: 10, max_items: 15, anchor_items: 4 },
};
const ready = {
  published: null,
  draft: null,
  bank: {
    eligible_questions: 15,
    questions_by_level: { A2: 5, B1: 5, B2: 5 },
    minimum_questions: 10,
    ready: true,
    blocking_reasons: [],
  },
  defaults: settings,
  resume_window_hours: 24,
  retake_interval_days: 7,
};
function response(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
function renderSetup() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <AdminDiagnosticPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Admin diagnostic configuration", () => {
  it("explains the missing public definition and saves a draft before publication", async () => {
    const calls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      calls.push(`${init?.method || "GET"} ${url}`);
      if (url.endsWith("/draft")) {
        expect(JSON.parse(String(init?.body))).toMatchObject({
          title: "Diagnostic personnalisé",
          min_items: 10,
          max_items: 15,
        });
        return response({
          ...ready,
          draft: { ...definition, title: "Diagnostic personnalisé" },
        });
      }
      if (url.endsWith("/publish")) {
        expect(JSON.parse(String(init?.body))).toEqual({
          expected_updated_at: definition.updated_at,
        });
        return response({
          ...ready,
          published: {
            ...definition,
            title: "Diagnostic personnalisé",
            status: "published",
            is_published: true,
          },
        });
      }
      return response(ready);
    });
    renderSetup();
    expect(
      await screen.findByText("Aucun diagnostic public"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Publier le diagnostic" }),
    ).toBeDisabled();
    expect(
      screen.getByText("15 questions publiées disponibles pour le diagnostic."),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Titre public"), {
      target: { value: "Diagnostic personnalisé" },
    });
    await userEvent.click(
      screen.getByRole("button", { name: "Créer le brouillon" }),
    );
    const publish = screen.getByRole("button", {
      name: "Publier le diagnostic",
    });
    await waitFor(() => expect(publish).toBeEnabled());
    await userEvent.click(publish);
    expect(await screen.findByText("En ligne")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Voir la page publique" }),
    ).toHaveAttribute("href", "/diagnostic");
    expect(calls.map((call) => call.split(" ")[0])).toEqual([
      "GET",
      "PUT",
      "POST",
    ]);
  });

  it("shows actionable bank blockers and prevents publication", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      response({
        ...ready,
        draft: definition,
        bank: {
          ...ready.bank,
          eligible_questions: 8,
          ready: false,
          blocking_reasons: ["Il manque des questions publiées de niveau B2."],
        },
      }),
    );
    renderSetup();
    expect(
      await screen.findByText("Il manque des questions publiées de niveau B2."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Publier le diagnostic" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("link", { name: "Ouvrir la banque de questions" }),
    ).toHaveAttribute("href", "/admin/questions");
  });

  it("requires saving changed settings before publishing a previously saved draft", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      response({ ...ready, draft: definition }),
    );
    renderSetup();
    const publish = await screen.findByRole("button", {
      name: "Publier le diagnostic",
    });
    expect(publish).toBeEnabled();
    fireEvent.change(screen.getByLabelText("Minimum de questions"), {
      target: { value: "12" },
    });
    await waitFor(() => expect(publish).toBeDisabled());
    expect(
      screen.getByText("Enregistrez vos modifications avant de publier."),
    ).toBeInTheDocument();
  });

  it("keeps the current publication visible when saving or publishing fails", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      String(input).endsWith("/publish")
        ? response(
            {
              error: {
                code: "DIAGNOSTIC_DRAFT_CHANGED",
                message:
                  "Le brouillon a été modifié. Rechargez la configuration.",
              },
            },
            409,
          )
        : response({
            ...ready,
            published: {
              ...definition,
              id: "previous",
              status: "published",
              is_published: true,
            },
            draft: definition,
          }),
    );
    renderSetup();
    await userEvent.click(
      await screen.findByRole("button", { name: "Publier le diagnostic" }),
    );
    expect(
      await screen.findByText(
        "Le brouillon a été modifié. Rechargez la configuration.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("En ligne")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Publier le diagnostic" }),
    ).toBeEnabled();
  });

  it("asks before withdrawing the public diagnostic and preserves its setup", async () => {
    let withdrawals = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input).endsWith("/unpublish")) {
        withdrawals += 1;
        return response(ready);
      }
      return response({
        ...ready,
        published: { ...definition, status: "published", is_published: true },
      });
    });
    renderSetup();
    await userEvent.click(
      await screen.findByRole("button", { name: "Retirer de l’accès public" }),
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Conserver en ligne" }),
    );
    expect(withdrawals).toBe(0);
    await userEvent.click(
      screen.getByRole("button", { name: "Retirer de l’accès public" }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Retirer le diagnostic" }),
    );
    expect(
      await screen.findByText("Aucun diagnostic public"),
    ).toBeInTheDocument();
    expect(withdrawals).toBe(1);
  });
});
