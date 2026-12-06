import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BillingHubPage } from "../src/features/billing";
import { telemetry } from "../src/features/analytics/telemetry";

// Mock telemetry
vi.mock("../src/features/analytics/telemetry", () => ({
  telemetry: {
    track: vi.fn(),
  },
}));
vi.mock("qrcode", () => ({
  toDataURL: vi.fn(async () => "data:image/png;base64,cXI="),
}));

const mockActiveSubscription = {
  id: "sub-123",
  user_id: "user-123",
  status: "active",
  plan_tier: "pro",
  product_name: "Essentiel",
  product_sku: "tef-essentiel",
  product_id: "prod-essentiel",
  price: { amount_cents: 1900, currency: "EUR", billing_interval: "monthly" },
  payment_method_management_available: true,
  current_period_start: "2026-09-01T00:00:00Z",
  current_period_end: "2026-10-01T00:00:00Z",
  cancel_at_period_end: false,
  provider: "stripe",
  provider_subscription_id: "sub_stripe_123",
  cancelled_at: null,
};

const mockCancellingSubscription = {
  ...mockActiveSubscription,
  cancel_at_period_end: true,
};

const mockFreeSubscription = {
  id: null,
  user_id: "user-123",
  status: "inactive",
  plan_tier: "free",
  current_period_start: null,
  current_period_end: null,
  cancel_at_period_end: false,
  provider: "mock",
  provider_subscription_id: null,
  payment_method_management_available: false,
  product_id: null,
  cancelled_at: null,
};

const mockCredits = {
  total_balance: 12,
  available_balance: 12,
  expiring_soon: 2,
  next_expiration_date: "2026-12-31T00:00:00Z",
  writing_credits: 12,
  speaking_credits: 5,
  active_grants: [
    {
      id: "grant-1",
      initial_credits: 5,
      remaining_credits: 4,
      grant_type: "promotional_grant",
      is_referral: true,
      allowed_features: ["ai_writing", "ai_speaking"],
      expires_at: "2026-12-31T00:00:00Z",
    },
    {
      id: "paid-1",
      initial_credits: 8,
      remaining_credits: 8,
      grant_type: "purchase",
    },
  ],
};

const mockUsage = {
  balance: 12,
  consumptions: [
    {
      id: "cons-1",
      user_id: "user-123",
      amount: 1,
      feature: "ai_writing",
      grant_type: "promotional_grant",
      is_referral: true,
      reference_id: "writing-1",
      created_at: "2026-09-18T10:00:00Z",
    },
  ],
  grants: [
    {
      id: "grant-1",
      user_id: "user-123",
      amount: 5,
      grant_type: "pack_purchase",
      source: "Pack 5 Crédits",
      expires_at: "2026-12-31T00:00:00Z",
      created_at: "2026-09-15T08:00:00Z",
    },
  ],
};

const mockReferral = {
  enabled: true,
  code: "test-ref",
  share_path: "/?ref=test-ref",
  monthly_cap: 20,
  reward_per_referral: 5,
  credits_earned_this_month: 5,
  total: 1,
  page: 1,
  page_size: 20,
  items: [
    {
      id: "referral-1",
      status: "credited",
      email_verified: true,
      diagnostic_completed: true,
      practice_days: 3,
      reward_credits: 5,
      rewarded_at: "2026-09-20T00:00:00Z",
    },
  ],
};

const accessDefaults = {
  allowed: true,
  unlimited: false,
  remaining: 0,
  reset_at: null,
  timezone: "UTC",
  credit_cost: 0,
  credit_balance: 0,
  requires_confirmation: false,
  enabled: true,
  upgrade_path: "/pricing",
  alternative_path: "/practice",
};
const freeAllowances = [
  {
    ...accessDefaults,
    feature: "exercises",
    included_limit: 15,
    remaining: 12,
    included_cycle: "one_time",
  },
  {
    ...accessDefaults,
    feature: "mock_tests",
    included_limit: 1,
    remaining: 1,
    included_cycle: "one_time",
  },
  {
    ...accessDefaults,
    feature: "ai_writing",
    included_limit: 1,
    included_cycle: "one_time",
    included_scope: "section_a",
    credit_cost: 1,
    credit_balance: 12,
  },
  {
    ...accessDefaults,
    feature: "ai_oral_practice",
    included_limit: 180,
    remaining: 100,
    included_cycle: "one_time",
  },
];
const paidAllowances = [
  { ...accessDefaults, feature: "exercises", unlimited: true, remaining: null },
  {
    ...accessDefaults,
    feature: "ai_speaking",
    included_limit: 1,
    remaining: 1,
    included_cycle: "one_time",
    wallet_credit_cost: 2,
  },
  {
    ...accessDefaults,
    feature: "ai_writing",
    included_limit: 5,
    remaining: 2,
    included_cycle: "billing_period",
    reset_at: "2026-12-31T05:00:00Z",
  },
  {
    ...accessDefaults,
    feature: "ai_oral_practice",
    included_limit: 1800,
    remaining: 60,
    included_cycle: "billing_period",
  },
];

const mockPackages = {
  benefits_available: true,
  plans: [
    {
      sku: "tef-essentiel",
      name: "Essentiel",
      eur_cents: 1900,
      tnd_monthly: 45,
      checkout_price_id: "price-essentiel",
    },
    {
      sku: "tef-intensif",
      name: "Intensif",
      eur_cents: 3900,
      tnd_monthly: 85,
      checkout_price_id: "price-intensif",
    },
    {
      sku: "tef-vip-examen",
      name: "VIP Examen",
      eur_cents: 6900,
      tnd_monthly: 145,
      checkout_price_id: null,
    },
  ],
};

const mockProducts = [
  {
    id: "prod-pro",
    sku: "tef-premium",
    name: "TEF Réussite Pro",
    product_type: "subscription",
    is_active: true,
    prices: [
      {
        id: "price-pro-annual",
        product_id: "prod-pro",
        amount_cents: 24000,
        currency: "EUR",
        billing_interval: "annual",
        is_active: true,
      },
    ],
    entitlements: [],
  },
  {
    id: "prod-pack-5",
    sku: "credit-pack-small",
    name: "Pack Crédits Découverte (10 crédits)",
    description: "10 crédits de pratique.",
    product_type: "credit_pack",
    is_active: true,
    prices: [
      {
        id: "price-pack-5",
        product_id: "prod-pack-5",
        amount_cents: 2000,
        currency: "cad",
        billing_interval: "one_time",
        is_active: true,
      },
    ],
    entitlements: [],
  },
];

const mockOrders = [
  {
    id: "ord-1",
    order_number: "CMD-2026-001",
    user_id: "user-123",
    status: "paid",
    currency: "cad",
    subtotal_cents: 2900,
    tax_cents: 0,
    total_cents: 2900,
    refunded_amount_cents: 0,
    provider: "stripe",
    provider_order_reference: "pi_123",
    paid_at: "2026-09-01T00:00:00Z",
    created_at: "2026-09-01T00:00:00Z",
    items: [
      {
        id: "item-1",
        product_id: "prod-pro",
        price_id: "price-pro-monthly",
        quantity: 1,
        unit_price_cents: 2900,
        total_price_cents: 2900,
        product_name: "Abonnement Candidat Pro (Mensuel)",
      },
    ],
  },
];

const mockInvoices = [
  {
    id: "inv-1",
    order_id: "ord-1",
    invoice_number: "FACT-2026-001",
    amount_cents: 2900,
    currency: "cad",
    pdf_url: "https://example.com/invoice-1.pdf",
    created_at: "2026-09-01T00:00:00Z",
  },
];

function renderBillingPage(initialRoute = "/billing") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        staleTime: 0,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <Routes>
          <Route path="/billing" element={<BillingHubPage />} />
          <Route
            path="/checkout"
            element={<div>Page de paiement sécurisé</div>}
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Page 21 — Student Billing & Subscription (/billing)", () => {
  let currentSub = mockActiveSubscription;
  const urgencyPriceId = "7c32e3ad-84cd-48a8-98bc-efc4983cc04a";

  beforeEach(() => {
    vi.clearAllMocks();
    currentSub = mockActiveSubscription;

    global.fetch = vi.fn().mockImplementation((url: string, options?: any) => {
      const urlStr = url.toString();
      if (urlStr.endsWith("/billing/urgency-pack")) {
        const paid = currentSub.plan_tier !== "free";
        return Promise.resolve(
          Response.json({
            price_id: urgencyPriceId,
            amount_cents: 1200,
            currency: "EUR",
            oral_seconds_added: 2700,
            writing_corrections_added: 10,
            oral_seconds_remaining: 900,
            writing_corrections_remaining: 3,
            subscription_active: paid,
            available_for_purchase: paid,
          }),
        );
      }
      if (urlStr.endsWith("/billing/checkout") && options?.method === "POST") {
        return Promise.resolve(
          Response.json(
            { error: { message: "Réessayez ultérieurement." } },
            { status: 502 },
          ),
        );
      }

      if (urlStr.includes("/api/v1/billing/subscription/cancel")) {
        currentSub = mockCancellingSubscription;
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => currentSub,
        });
      }

      if (urlStr.includes("/api/v1/billing/subscription/resume")) {
        currentSub = mockActiveSubscription;
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => currentSub,
        });
      }

      if (urlStr.includes("/api/v1/billing/subscription")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => currentSub,
        });
      }

      if (urlStr.includes("/api/v1/billing/credits")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => mockCredits,
        });
      }

      if (urlStr.includes("/api/v1/billing/usage")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => mockUsage,
        });
      }

      if (urlStr.includes("/students/me/referrals"))
        return Promise.resolve(Response.json(mockReferral));
      if (urlStr.includes("/students/me/allowances"))
        return Promise.resolve(
          Response.json(
            currentSub.plan_tier === "free" ? freeAllowances : paidAllowances,
          ),
        );
      if (urlStr.includes("/api/v1/billing/portal")) {
        return Promise.resolve(
          Response.json(
            { error: { message: "Réessayez ultérieurement." } },
            { status: 502 },
          ),
        );
      }

      if (urlStr.includes("/api/v1/learning/packages"))
        return Promise.resolve(Response.json(mockPackages));

      if (urlStr.includes("/api/v1/billing/products")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => mockProducts,
        });
      }

      if (urlStr.includes("/api/v1/billing/orders")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => mockOrders,
        });
      }

      if (urlStr.includes("/api/v1/billing/invoices")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => mockInvoices,
        });
      }

      if (urlStr.includes("/api/v1/billing/checkout/sess_123")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            session_id: "sess_123",
            order_id: "ord-1",
            order_number: "CMD-2026-001",
            status: "paid",
            paid: true,
            total_cents: 2900,
            currency: "cad",
          }),
        });
      }

      if (urlStr.includes("/api/v1/notifications")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ items: [], unread_count: 0 }),
        });
      }

      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({}),
      });
    });
  });

  it("shows the real subscription and renewal", async () => {
    renderBillingPage();

    expect(
      await screen.findByRole("heading", { name: "Essentiel", level: 2 }),
    ).toBeInTheDocument();
    expect(screen.getByText("Prochain renouvellement")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Gérer le moyen de paiement" }),
    ).toBeEnabled();
  });

  it("shows only the current monthly catalog and guards against duplicate subscriptions", async () => {
    renderBillingPage();

    expect(
      await screen.findByText("Votre abonnement actuel"),
    ).toBeInTheDocument();
    const offers = screen.getByRole("region", { name: "Formules disponibles" });
    expect(
      within(offers)
        .getAllByRole("heading", { level: 3 })
        .map((heading) => heading.textContent),
    ).toEqual(["Essentiel", "Intensif", "VIP Examen"]);
    expect(within(offers).queryByText(/Réussite Pro/)).toBeNull();
    expect(
      screen.queryByRole("tab", { name: "Facturation annuelle" }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: /Choisir l’offre/ }),
    ).toBeNull();
  });

  it("keeps a retired subscription visible to its owner with existing management actions", async () => {
    currentSub = {
      ...mockActiveSubscription,
      product_name: "TEF Réussite Pro",
      product_sku: "tef-premium",
      price: {
        amount_cents: 24000,
        currency: "EUR",
        billing_interval: "annual",
      },
    };
    renderBillingPage();

    expect(
      await screen.findByRole("heading", {
        name: "TEF Réussite Pro",
        level: 2,
      }),
    ).toBeInTheDocument();
    expect(screen.getByText(/240.*€.*\/ an/)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Résilier l’abonnement" }),
    ).toBeEnabled();
    await screen.findByRole("heading", { name: "VIP Examen" });
    expect(
      within(
        screen.getByRole("region", { name: "Formules disponibles" }),
      ).queryByText(/Réussite Pro/),
    ).toBeNull();
  });

  it("allows a free student to choose a published subscription", async () => {
    currentSub = mockFreeSubscription;
    const user = userEvent.setup();
    renderBillingPage();
    expect(
      await screen.findByRole("heading", { name: "Gratuit" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Résilier l’abonnement" }),
    ).toBeNull();
    expect(
      await screen.findByText("Disponible prochainement"),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Choisir l’offre VIP Examen" }),
    ).toBeNull();
    await user.click(
      screen.getByRole("button", { name: "Choisir l’offre Essentiel" }),
    );
    expect(screen.getByText("Page de paiement sécurisé")).toBeInTheDocument();
  });

  it("shows credit usage and the current pack without legacy recharges", async () => {
    const user = userEvent.setup();
    renderBillingPage();
    await user.click(screen.getByRole("tab", { name: "Crédits", exact: true }));
    expect(
      await screen.findByRole("heading", { name: "Mes crédits" }),
    ).toBeInTheDocument();
    expect(await screen.findByText("2 sur 5 restants")).toBeInTheDocument();
    expect(
      screen.getByText("Temps restant · 1 min sur 30 min"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/2 crédits par évaluation admissible/),
    ).toBeInTheDocument();
    expect(await screen.findByText(/\+5 crédits/)).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "Pack Urgence IA" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Recharger mes crédits")).not.toBeInTheDocument();
    expect(
      screen.queryByText(/Pack Crédits Découverte/),
    ).not.toBeInTheDocument();
    expect(
      vi
        .mocked(fetch)
        .mock.calls.some(([url]) => String(url).endsWith("/billing/products")),
    ).toBe(false);
  });

  it("shows free allowances and traces wallet debits to referral credits", async () => {
    currentSub = mockFreeSubscription;
    renderBillingPage("/billing?section=credits");

    expect(await screen.findByText("12 sur 15 restants")).toBeInTheDocument();
    expect(screen.getByText("Une seule fois · Section A")).toBeInTheDocument();
    expect(
      screen.getByText("Temps restant · 1 min 40 s sur 3 min"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/1 crédit par utilisation, avec votre confirmation/),
    ).toBeInTheDocument();
    expect(
      await screen.findByText("Solde utilisable par activité"),
    ).toBeInTheDocument();
    expect(screen.getByText("4 sur 5 restants")).toBeInTheDocument();
    expect(screen.getByText(/Parrainage · .*septembre/)).toBeInTheDocument();
    expect(screen.getByText("-1 crédit")).toBeInTheDocument();
  });

  it("offers the separate one-time pack to paid students and returns to Credits", async () => {
    const user = userEvent.setup();
    renderBillingPage("/billing?section=credits");
    expect(
      await screen.findByRole("heading", { name: "Pack Urgence IA" }),
    ).toBeInTheDocument();
    expect(screen.getByText("+45 min")).toBeInTheDocument();
    expect(screen.getByText("+10 corrections")).toBeInTheDocument();
    expect(screen.getByText("Paiement unique")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Acheter le pack" }));
    expect(
      await screen.findByText("Paiement indisponible"),
    ).toBeInTheDocument();
    const call = vi
      .mocked(fetch)
      .mock.calls.find(
        ([url, options]) =>
          String(url).endsWith("/billing/checkout") &&
          options?.method === "POST",
      );
    const sent = JSON.parse(String(call?.[1]?.body));
    expect(sent.price_id).toBe(urgencyPriceId);
    expect(sent.success_url).toContain(
      "/billing?section=credits&status=success",
    );
  });

  it("shows the preserved pack balance after a paid subscription ends", async () => {
    currentSub = mockFreeSubscription;
    renderBillingPage("/billing?section=credits");
    expect(
      await screen.findByText("Solde du pack en pause"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/15 min de conversation · 3 corrections/),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Acheter le pack" }),
    ).toBeNull();
  });

  it("shows payment details and links to an available receipt", async () => {
    const user = userEvent.setup();
    renderBillingPage("/billing?section=payments");

    expect(
      await screen.findByRole("heading", { name: "Historique des paiements" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Facture #FACT-2026-001")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /PDF/i })).toHaveAttribute(
      "href",
      mockInvoices[0].pdf_url,
    );
    await user.click(
      screen.getByRole("button", {
        name: "Détails de la commande CMD-2026-001",
      }),
    );
    const dialog = screen.getByRole("dialog", {
      name: "Commande CMD-2026-001",
    });
    expect(within(dialog).getByText("Taxes")).toBeInTheDocument();
  });

  it("reports Stripe portal failures and keeps the student in billing", async () => {
    const user = userEvent.setup();
    renderBillingPage("/billing?section=payments");

    await user.click(
      await screen.findByRole("button", { name: "Ouvrir le portail Stripe" }),
    );
    expect(await screen.findByText("Portail indisponible")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Paiements" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it("copies the existing referral link and shows earned credits and milestones", async () => {
    const user = userEvent.setup();
    renderBillingPage();
    await user.click(screen.getByRole("tab", { name: "Parrainage" }));

    const link = await screen.findByLabelText("Lien à partager");
    expect(link).toHaveValue(
      new URL("/?ref=test-ref", window.location.origin).href,
    );
    expect(
      await screen.findByRole("img", { name: "QR code du lien d’invitation" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Télécharger le QR code" }),
    ).toHaveAttribute("download", "prep-your-tef-parrainage.png");
    await user.click(screen.getByRole("button", { name: "Copier le lien" }));
    expect(
      await screen.findByText("Lien d’invitation copié."),
    ).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe(
      (link as HTMLInputElement).value,
    );
    expect(
      screen.getByText("5 / 20 crédits gagnés ce mois-ci"),
    ).toBeInTheDocument();
    expect(screen.getByText("Bonus attribué")).toBeInTheDocument();
    expect(screen.getByText(/Pratique 3\/3 jours/)).toBeInTheDocument();
  });

  it("opens cancellation dialog, explains consequences, and cancels subscription", async () => {
    const user = userEvent.setup();
    renderBillingPage();

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Essentiel", level: 2 }),
      ).toBeInTheDocument();
    });

    // Click cancel button
    const cancelBtn = screen.getByRole("button", {
      name: "Résilier l’abonnement",
    });
    await user.click(cancelBtn);

    // Dialog appears
    expect(screen.getByText("Résilier votre abonnement")).toBeInTheDocument();
    expect(screen.getByText(/Ce qui va se passer :/)).toBeInTheDocument();

    // Confirm cancel
    const confirmBtn = screen.getByRole("button", {
      name: "Confirmer la résiliation",
    });
    await user.click(confirmBtn);

    await waitFor(() => {
      expect(telemetry.track).toHaveBeenCalledWith("subscription_cancelled");
    });
  });

  it("handles checkout return with session_id, polls status, and displays success banner", async () => {
    renderBillingPage("/billing?session_id=sess_123&status=success");

    await waitFor(() => {
      expect(
        screen.getByText("Paiement confirmé avec succès !"),
      ).toBeInTheDocument();
    });

    expect(
      screen.getByText("Votre espace de facturation a été actualisé."),
    ).toBeInTheDocument();

    expect(telemetry.track).toHaveBeenCalledWith(
      "payment_confirmed",
      expect.objectContaining({ sessionId: "sess_123" }),
    );
  });
});
