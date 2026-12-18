import {
  cleanup,
  render,
  screen,
  waitFor,
  fireEvent,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "@/features/auth/AuthContext";
import { LandingPage } from "@/features/landing/LandingPage";
import { LoginPage } from "@/features/auth/LoginPage";

function renderJourney(path = "/") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  client.setQueryData(["release"], { stage: "paid_launch", live: true });
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/register"
              element={<LoginPage initialTab="register" />}
            />
            <Route
              path="/diagnostic"
              element={<div>Diagnostic introduction</div>}
            />
            <Route
              path="/diagnostic/:id/results"
              element={<div>Saved diagnostic result</div>}
            />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.restoreAllMocks();
});

describe("Landing and account journey", () => {
  it("starts with a student-facing landing page and leads to the diagnostic without an account", async () => {
    const fetch = vi.spyOn(globalThis, "fetch");
    renderJourney();
    expect(
      screen.getByRole("heading", {
        name: /Un objectif TEF\.\s*Un plan clair pour avancer\./,
      }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/System Foundation|FastAPI|Production-grade/),
    ).not.toBeInTheDocument();
    await userEvent.click(
      screen.getAllByRole("link", { name: "Commencer mon diagnostic" })[0],
    );
    expect(screen.getByText("Diagnostic introduction")).toBeInTheDocument();
    expect(
      fetch.mock.calls.filter(([input]) => !String(input).endsWith("/auth/me")),
    ).toHaveLength(0);
  });
  it("explains the account gate and the reading-only estimate before starting", async () => {
    renderJourney();
    await userEvent.click(
      screen.getByRole("button", {
        name: "Dois-je créer un compte avant de commencer ?",
      }),
    );
    expect(
      screen.getByText(/À la fin, créez un compte gratuit/),
    ).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", {
        name: "Que mesure ce premier diagnostic ?",
      }),
    );
    expect(
      screen.getByText(
        /Il donne un repère préliminaire en compréhension écrite/,
      ),
    ).toBeInTheDocument();
  });
  it("lets visitors explore daily budgets without starting an attempt or making API requests", async () => {
    const fetch = vi.spyOn(globalThis, "fetch");
    renderJourney();
    expect(screen.getByRole("tabpanel")).toHaveTextContent(
      "Comprendre les implicites",
    );
    await userEvent.click(screen.getByRole("tab", { name: "15 min" }));
    expect(screen.getByRole("tabpanel")).toHaveTextContent(
      "Repérer les informations clés",
    );
    expect(screen.getByRole("tabpanel")).not.toHaveTextContent(
      "Compréhension orale",
    );
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "30 min" })).toHaveFocus();
    expect(screen.getByRole("tabpanel")).toHaveTextContent(
      "Retrouver le détail décisif",
    );
    expect(
      fetch.mock.calls.filter(([input]) => !String(input).endsWith("/auth/me")),
    ).toHaveLength(0);
  });
  it("keeps the saved diagnostic destination when changing between sign-in and registration", async () => {
    renderJourney("/register?next=/diagnostic/attempt-1/results");
    expect(screen.getByText("Diagnostic sauvegardé")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Connexion" }));
    expect(
      screen.getByRole("button", { name: "Se connecter" }),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Créer un compte" }));
    expect(
      screen.getByText(
        /Après connexion, vous retrouvez directement vos résultats/,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Votre diagnostic vous attend." }),
    ).toBeInTheDocument();
  });
  it("takes account-first registration to the diagnostic instead of an empty dashboard", async () => {
    let payload: Record<string, unknown> | undefined;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      if (String(input).includes("/auth/register")) {
        payload = JSON.parse(String(init?.body));
        return {
          ok: true,
          json: async () => ({
            access_token: "registration-fixture",
            user: {
              id: "student",
              email: "student@example.test",
              role: "student",
            },
          }),
        } as Response;
      }
      return { ok: false, status: 404, json: async () => ({}) } as Response;
    });
    renderJourney("/register");
    fireEvent.change(screen.getByLabelText("Adresse courriel"), {
      target: { value: "student@example.test" },
    });
    fireEvent.change(screen.getByLabelText("Mot de passe"), {
      target: { value: "MyTestPassword123!" },
    });
    await userEvent.click(
      screen.getByRole("button", { name: "Créer mon compte" }),
    );
    expect(
      await screen.findByText("Diagnostic introduction"),
    ).toBeInTheDocument();
    expect(payload?.target_exam).toBe("TEF Canada");
    expect(payload?.target_level).toBe("B2");
  });
  it("returns a post-diagnostic registration directly to the persisted result", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input) =>
        ({
          ok: String(input).includes("/auth/register"),
          status: String(input).includes("/auth/register") ? 201 : 404,
          json: async () =>
            String(input).includes("/auth/register")
              ? {
                  access_token: "registration-fixture",
                  user: {
                    id: "student",
                    email: "student@example.test",
                    role: "student",
                  },
                }
              : {},
        }) as Response,
    );
    renderJourney("/register?next=/diagnostic/attempt-1/results");
    fireEvent.change(screen.getByLabelText("Adresse courriel"), {
      target: { value: "student@example.test" },
    });
    fireEvent.change(screen.getByLabelText("Mot de passe"), {
      target: { value: "MyTestPassword123!" },
    });
    await userEvent.click(
      screen.getByRole("button", { name: "Créer mon compte" }),
    );
    expect(
      await screen.findByText("Saved diagnostic result"),
    ).toBeInTheDocument();
  });
  it("validates registration locally and keeps the form after errors", async () => {
    const fetch = vi.spyOn(globalThis, "fetch");
    renderJourney("/register");
    fireEvent.change(screen.getByLabelText("Adresse courriel"), {
      target: { value: "invalid" },
    });
    fireEvent.change(screen.getByLabelText("Mot de passe"), {
      target: { value: "short" },
    });
    await userEvent.click(
      screen.getByRole("button", { name: "Créer mon compte" }),
    );
    await waitFor(() =>
      expect(
        screen.getByText("Utilisez au moins 12 caractères."),
      ).toBeInTheDocument(),
    );
    expect(
      screen.getByText("Saisissez une adresse courriel valide."),
    ).toBeInTheDocument();
    expect(
      fetch.mock.calls.filter(([input]) => !String(input).endsWith("/auth/me")),
    ).toHaveLength(0);
  });
});
