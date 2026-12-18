import { cleanup, render, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { beforeEach, afterEach, describe, it, expect, vi } from "vitest";
import { AuthProvider } from "@/features/auth/AuthContext";
import { LoginPage } from "@/features/auth/LoginPage";

const provider = vi.hoisted(() => ({
  signUp: vi.fn(),
  signIn: vi.fn(),
  resend: vi.fn(),
}));
vi.mock("@/core/config", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/core/config")>();
  return {
    ...actual,
    config: {
      ...actual.config,
      supabaseAnonKey: "public-key-for-isolated-auth-tests",
    },
  };
});
vi.mock("@/core/supabase", () => ({
  supabase: {
    auth: {
      getSession: async () => ({ data: { session: null } }),
      onAuthStateChange: () => ({
        data: { subscription: { unsubscribe: () => {} } },
      }),
      signUp: provider.signUp,
      signInWithPassword: provider.signIn,
      resend: provider.resend,
    },
  },
}));

function renderAuth(path = "/register?next=/diagnostic/attempt-1/results") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  client.setQueryData(["release"], { stage: "paid_launch", live: true });
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route
              path="/register"
              element={<LoginPage initialTab="register" />}
            />
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/diagnostic/:id/results"
              element={<div>Saved result</div>}
            />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}
async function submitRegistration() {
  fireEvent.change(screen.getByLabelText("Adresse courriel"), {
    target: { value: "student@example.test" },
  });
  fireEvent.change(screen.getByLabelText("Mot de passe"), {
    target: { value: "MyTestPassword123!" },
  });
  await userEvent.click(
    screen.getByRole("button", { name: "Créer mon compte" }),
  );
}
beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  provider.signUp.mockResolvedValue({
    data: { user: { id: "pending-user" }, session: null },
    error: null,
  });
  provider.resend.mockResolvedValue({ data: {}, error: null });
});
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.restoreAllMocks();
});

describe("Account confirmation after the diagnostic", () => {
  it("keeps backend-fallback signup at verification and preserves the result destination", async () => {
    provider.signUp.mockResolvedValue({
      data: { user: null, session: null },
      error: { message: "Provider temporarily unavailable" },
    });
    const fetch = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(
        async (input) =>
          new Response(
            JSON.stringify(
              String(input).endsWith("/auth/register")
                ? {
                    status: "verification_required",
                    email: "student@example.test",
                  }
                : { error: { code: "UNAUTHORIZED" } },
            ),
            {
              status: String(input).endsWith("/auth/register") ? 201 : 401,
              headers: { "Content-Type": "application/json" },
            },
          ),
      );
    renderAuth();
    await submitRegistration();
    expect(
      await screen.findByRole("heading", { name: "Vérifiez votre courriel." }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Saved result")).not.toBeInTheDocument();
    expect(localStorage.getItem("auth_token")).toBeNull();
    const registration = fetch.mock.calls.find(([input]) =>
      String(input).endsWith("/auth/register"),
    );
    expect(
      new URL(
        JSON.parse(registration?.[1]?.body as string).email_redirect_to,
      ).searchParams.get("next"),
    ).toBe("/diagnostic/attempt-1/results");
  });

  it("lets an unconfirmed returning member request a new confirmation link", async () => {
    provider.signIn.mockResolvedValue({
      data: { session: null },
      error: { code: "email_not_confirmed", message: "Email not confirmed" },
    });
    const fetch = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        if (String(input).endsWith("/auth/v1/settings")) {
          return Response.json({ external: { google: false } });
        }
        return Response.json({}, { status: 401 });
      });
    renderAuth("/login?next=/diagnostic/attempt-1/results");
    fireEvent.change(screen.getByLabelText("Adresse courriel"), {
      target: { value: "student@example.test" },
    });
    fireEvent.change(screen.getByLabelText("Mot de passe"), {
      target: { value: "MyTestPassword123!" },
    });
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(
      await screen.findByRole("heading", { name: "Vérifiez votre courriel." }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Renvoyer le lien" }),
    ).toBeInTheDocument();
    expect(
      fetch.mock.calls.filter(
        ([input]) => !/\/auth\/(me|v1\/settings)$/.test(String(input)),
      ),
    ).toHaveLength(0);
  });
  it("keeps an unconfirmed account on the verification step with the diagnostic return URL", async () => {
    const fetch = vi.spyOn(globalThis, "fetch");
    renderAuth();
    await submitRegistration();
    expect(
      await screen.findByRole("heading", { name: "Vérifiez votre courriel." }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Saved result")).not.toBeInTheDocument();
    expect(localStorage.getItem("auth_token")).toBeNull();
    expect(
      fetch.mock.calls.filter(([input]) => !String(input).endsWith("/auth/me")),
    ).toHaveLength(0);
    const request = provider.signUp.mock.calls[0][0];
    const callback = new URL(request.options.emailRedirectTo);
    expect(callback.origin).toBe(window.location.origin);
    expect(callback.pathname).toBe("/login");
    expect(callback.searchParams.get("next")).toBe(
      "/diagnostic/attempt-1/results",
    );
    expect(
      screen.getByRole("link", { name: "J’ai confirmé, me connecter" }),
    ).toHaveAttribute(
      "href",
      "/login?next=%2Fdiagnostic%2Fattempt-1%2Fresults",
    );
  });
  it("can request another confirmation link and then return to sign-in", async () => {
    renderAuth();
    await submitRegistration();
    await userEvent.click(
      await screen.findByRole("button", { name: "Renvoyer le lien" }),
    );
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Un nouveau lien de confirmation a été demandé.",
    );
    expect(provider.resend).toHaveBeenCalledTimes(1);
    await userEvent.click(
      screen.getByRole("link", { name: "J’ai confirmé, me connecter" }),
    );
    expect(
      await screen.findByRole("button", { name: "Se connecter" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Vérifiez votre courriel." }),
    ).not.toBeInTheDocument();
    expect(screen.getByLabelText("Mot de passe")).toHaveValue("");
  });
  it("keeps the confirmation screen and offers retry when sending fails", async () => {
    provider.resend.mockResolvedValue({
      data: null,
      error: new Error("rate limited"),
    });
    renderAuth();
    await submitRegistration();
    await userEvent.click(
      await screen.findByRole("button", { name: "Renvoyer le lien" }),
    );
    expect(
      await screen.findByText(
        "L’envoi n’a pas abouti. Patientez un moment avant de réessayer.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Renvoyer le lien" }),
    ).toBeEnabled();
  });
  it("does not fall back to registering a second account when the provider accepted signup but the profile cannot load", async () => {
    provider.signUp.mockResolvedValue({
      data: {
        user: { id: "created-user" },
        session: { access_token: "signup-fixture" },
      },
      error: null,
    });
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: false,
      status: 503,
      json: async () => ({}),
    } as Response);
    renderAuth();
    await submitRegistration();
    expect(
      await screen.findByText(
        "Votre compte a été créé. Connectez-vous pour continuer.",
      ),
    ).toBeInTheDocument();
    expect(
      fetch.mock.calls.every(
        ([input]) => !String(input).includes("/auth/register"),
      ),
    ).toBe(true);
    expect(screen.queryByText("Saved result")).not.toBeInTheDocument();
  });
});
