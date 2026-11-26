import {
  render,
  screen,
  cleanup,
  fireEvent,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { beforeEach, afterEach, it, expect, vi, describe } from "vitest";
import { AssessmentListPage } from "@/features/admin/assessments/AssessmentListPage";
import { AssessmentWorkspacePage } from "@/features/admin/assessments/AssessmentWorkspacePage";
import {
  assessment,
  section,
  question,
  page,
  json,
} from "./fixtures/assessmentManagement";

vi.mock("@/features/admin/AdminLayout", () => ({
  AdminLayout: ({ children }: { children: ReactNode }) => (
    <main>{children}</main>
  ),
}));
function show(path = "/admin/assessments") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/admin/assessments" element={<AssessmentListPage />} />
          <Route
            path="/admin/assessments/:id"
            element={<AssessmentWorkspacePage />}
          />
        </Routes>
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

describe("Assessment management", () => {
  it("creates a real draft with supported values then opens the content editor", async () => {
    let created = false;
    let payload: Record<string, unknown> | undefined;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/admin/assessments") && init?.method === "POST") {
        created = true;
        payload = JSON.parse(String(init.body));
        return json(
          {
            ...assessment,
            title: "Nouvelle épreuve",
            section_count: 0,
            question_count: 0,
          },
          201,
        );
      }
      if (url.includes("/sections")) return json(page([]));
      if (url.includes("assessment-1"))
        return json({
          ...assessment,
          title: "Nouvelle épreuve",
          section_count: 0,
          question_count: 0,
        });
      return json({ ...page(created ? [assessment] : []), status_counts: {} });
    });
    show();
    await userEvent.click(
      screen.getByRole("button", { name: "Créer une évaluation" }),
    );
    fireEvent.change(screen.getByLabelText("Titre de l’évaluation"), {
      target: { value: "Nouvelle épreuve" },
    });
    fireEvent.change(screen.getByLabelText("Durée en minutes"), {
      target: { value: "30" },
    });
    await userEvent.click(
      screen.getByRole("button", { name: "Créer le brouillon" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Nouvelle épreuve" }),
    ).toBeInTheDocument();
    expect(payload).toMatchObject({
      title: "Nouvelle épreuve",
      duration_seconds: 1800,
      scoring_policy: "standard_points",
      navigation_policy: "free",
      max_attempts: null,
      pass_percentage: null,
    });
    expect(payload).not.toHaveProperty("status");
    expect(screen.getByText("Composez votre évaluation")).toBeInTheDocument();
  });

  it("applies server filters and pagination from the URL", async () => {
    const requests: URL[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      requests.push(new URL(String(input), "http://testserver"));
      return json({
        ...page([
          { ...assessment, assessment_type: "listening", status: "published" },
        ]),
        total: 25,
        page: 2,
        status_counts: { published: 25 },
      });
    });
    show("/admin/assessments?q=logique&type=listening&status=published&page=2");
    await screen.findByRole("link", { name: assessment.title });
    expect(requests[0].searchParams.get("assessment_type")).toBe("listening");
    expect(requests[0].searchParams.get("status")).toBe("published");
    expect(requests[0].searchParams.get("q")).toBe("logique");
    expect(screen.getByRole("button", { name: "Précédent" })).toBeEnabled();
    await userEvent.click(screen.getByRole("button", { name: "Précédent" }));
    await waitFor(() =>
      expect(requests.at(-1)?.searchParams.get("page")).toBe("1"),
    );
  });

  it("shows validation results and publishes through the server gate", async () => {
    let published = false;
    const actions: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/validate")) {
        actions.push("validate");
        return json({
          is_valid: true,
          errors: [],
          warnings: [
            { message: "Vérifiez la consigne audio.", field: "instructions" },
          ],
        });
      }
      if (url.endsWith("/publish")) {
        actions.push("publish");
        published = true;
        return json({
          ...assessment,
          status: "published",
          is_published: true,
          editable: false,
        });
      }
      if (url.endsWith("/questions?page=1&page_size=20"))
        return json(page([question]));
      if (url.includes("/sections?")) return json(page([section]));
      return json(
        published
          ? {
              ...assessment,
              status: "published",
              is_published: true,
              editable: false,
            }
          : assessment,
      );
    });
    show("/admin/assessments/assessment-1");
    await userEvent.click(
      await screen.findByRole("button", { name: "Vérifier l’évaluation" }),
    );
    expect(
      await screen.findByText("Évaluation prête à publier"),
    ).toBeInTheDocument();
    expect(screen.getByText("Vérifiez la consigne audio.")).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Publier", exact: true }),
    );
    expect(
      await screen.findByText("Version en lecture seule"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Créer une nouvelle version" }),
    ).toBeInTheDocument();
    expect(actions).toEqual(["validate", "publish"]);
  });

  it("protects unsaved settings from publication and supports cancelling them", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      String(input).includes("/sections?")
        ? json(page([section]))
        : String(input).includes("/questions?")
          ? json(page([question]))
          : json(assessment),
    );
    show("/admin/assessments/assessment-1?tab=settings");
    const title = await screen.findByLabelText("Titre de l’évaluation");
    fireEvent.change(title, { target: { value: "Changement non enregistré" } });
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Publier", exact: true }),
      ).toBeDisabled(),
    );
    await userEvent.click(
      screen.getByRole("tab", { name: "Suivi des tentatives" }),
    );
    expect(screen.getByLabelText("Titre de l’évaluation")).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Annuler les modifications" }),
    );
    expect(screen.getByLabelText("Titre de l’évaluation")).toHaveValue(
      assessment.title,
    );
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Publier", exact: true }),
      ).toBeEnabled(),
    );
  });

  it("attaches published bank questions and removes only their section link", async () => {
    let attached = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (init?.method === "POST" && url.endsWith("/questions")) {
        expect(JSON.parse(String(init.body))).toEqual({
          question_ids: [question.id],
        });
        attached = true;
        return new Response(null, { status: 204 });
      }
      if (init?.method === "DELETE") {
        attached = false;
        return new Response(null, { status: 204 });
      }
      if (url.includes("/bank?"))
        return json(page(attached ? [] : [question], 10));
      if (url.includes("/questions?"))
        return json(page(attached ? [question] : []));
      if (url.includes("/sections?"))
        return json(page([{ ...section, question_count: attached ? 1 : 0 }]));
      return json({ ...assessment, question_count: attached ? 1 : 0 });
    });
    show("/admin/assessments/assessment-1");
    await userEvent.click(
      await screen.findByRole("button", { name: "Ajouter des questions" }),
    );
    await userEvent.click(
      await screen.findByRole("checkbox", {
        name: new RegExp(question.prompt),
      }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Ajouter 1 question(s)" }),
    );
    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
    );
    expect(await screen.findByText(question.prompt)).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Retirer de la section" }),
    );
    await waitFor(() =>
      expect(screen.queryByText(question.prompt)).not.toBeInTheDocument(),
    );
  });

  it("tracks recorded scores and never invents a grade for an expired attempt", async () => {
    const attempts = [
      {
        id: "attempt-1",
        learner_email: "student@example.test",
        learner_name: null,
        status: "expired",
        started_at: "2026-11-21T09:00:00Z",
        expires_at: "2026-11-21T09:30:00Z",
        submitted_at: null,
        answered_count: 0,
        question_count: 1,
        score_percentage: null,
        estimated_level: null,
        version: 1,
      },
    ];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      String(input).includes("/attempts?")
        ? json({ ...page(attempts), status_counts: { expired: 1 } })
        : json({ ...assessment, attempt_count: 1 }),
    );
    show("/admin/assessments/assessment-1?tab=tracking");
    expect(await screen.findByText("student@example.test")).toBeInTheDocument();
    expect(screen.getByText("Expirée")).toBeInTheDocument();
    expect(screen.getByText("Pas de note enregistrée")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Voir les résultats/ }),
    ).not.toBeInTheDocument();
  });
});
