# TEF Platform — Complete Billing & Monetization System Guide

This document provides a comprehensive technical and operational explanation of how the billing, subscriptions, credits, and teacher compensation system works across the TEF platform.

---

## Table of Contents

1. [Architectural Overview & Core Principles](#1-architectural-overview--core-principles)
2. [Product Catalog & Monetization Models](#2-product-catalog--monetization-models)
3. [Entitlements & Learning Access Engine](#3-entitlements--learning-access-engine)
4. [Credits Management System](#4-credits-management-system)
5. [Teacher Booking & Monetization Mutex](#5-teacher-booking--monetization-mutex)
6. [Checkout Pipeline & Payment Processing](#6-checkout-pipeline--payment-processing)
7. [Webhook Ingestion & Idempotency](#7-webhook-ingestion--idempotency)
8. [Subscription Lifecycle Management](#8-subscription-lifecycle-management)
9. [Ledger, Invoicing, Taxes & Refunds](#9-ledger-invoicing-taxes--refunds)
10. [Frontend User Experience](#10-frontend-user-experience)
11. [Code Map & Key References](#11-code-map--key-references)

---

## Configure the monthly learning plans in Stripe

The catalog migration adds Essentiel (€19), Intensif (€39), and VIP Examen (€69). The three DT offers are listed as upcoming. Stripe Checkout sells the fixed EUR prices.

1. In the target API environment, apply Alembic migrations. Set `PAYMENT_PROVIDER=stripe` and store the matching `STRIPE_SECRET_KEY` in that environment's secret configuration.
2. From `apps/api`, run `uv run python -m app.cli.provision_stripe_learning_prices`. The command finds the sandbox prices by lookup key and saves their IDs in PostgreSQL. Pass `--live` only for a database and Stripe key intended for real payments. Hosted environments can instead set `STRIPE_LEARNING_PRICE_IDS` to a JSON mapping from plan SKU to the Stripe Price ID. Keep `STRIPE_TEST_MODE_ONLY=true` on a hosted test site.
3. Register a webhook for `/api/v1/billing/webhooks/stripe` on the target API. Subscribe to `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `checkout.session.expired`, `invoice.paid`, `invoice.payment_failed`, `customer.subscription.updated`, and `customer.subscription.deleted`. Store the endpoint's signing secret as `STRIPE_WEBHOOK_SECRET`.
4. Verify the published CE + CO mock and AI writing and speaking providers in that environment. Enable `LEARNING_PAID_PACKAGES_ENABLED` once checkout and renewal are verified. Existing paid plans keep their current allowance rules and can be managed through the subscription page.

For local sandbox testing, forward Stripe CLI events to `http://localhost:8000/api/v1/billing/webhooks/stripe` and use the signing secret from that listener. Add the one-time €12 Pack Urgence IA price under `tef-pack-urgence-ia` in `STRIPE_LEARNING_PRICE_IDS` when using a named sandbox price. The sandbox customer portal needs payment method updates enabled.

The sandbox checkout uses the fixed EUR amount and standard Stripe Checkout. Confirm production tax handling separately before configuring live prices and collecting payment. Standalone live speaking practice uses its own seconds-based allowance with the billing period. Starting a structured speaking exam uses the existing exam path.

## 1. Architectural Overview & Core Principles

The billing system is built on four non-negotiable architectural foundations:

1. **PostgreSQL is the Authoritative System of Record**:
   - Subscriptions, product entitlements, credit accounts, orders, and teacher commissions are authoritatively stored in PostgreSQL.
   - Redis is ephemeral only (caching/sessions) and is **never** used for authoritative financial state.
2. **Zero-Trust for Browser Financial State**:
   - A client redirect back to `/checkout/success` **never** marks an order as paid or grants entitlements.
   - Orders are fulfilled exclusively through cryptographically signed server-to-server webhooks or authoritative backend API session lookups.
   - Prices, plans, currencies, and credit packs are resolved strictly on the server from the database catalog.
3. **Zero Card Data Exposure (PCI-DSS Compliance)**:
   - The platform never accepts, processes, logs, or stores raw credit card numbers or CVVs.
   - Payment capture is delegated to Stripe via provider-hosted Checkout Sessions or the Stripe Customer Portal.
4. **Integer Minor Units**:
   - All financial amounts use integer minor units (`amount_cents`, e.g. 2900 = 29.00 EUR) to eliminate floating-point rounding errors.
   - Default currency is `EUR` (ISO 4217).
5. **Provider Decoupling (Dependency Inversion)**:
   - Domain code depends on the `PaymentProvider` protocol (`app/integrations/payments/base.py`).
   - Production uses `StripePaymentProvider`; automated tests use `MockPaymentProvider` for 100% offline, deterministic execution without external network calls.

```
┌────────────────────────────────────────────────────────┐
│                   Domain Services                      │
│ (BillingService, CreditsService, TeacherBillingService)│
└───────────────────────────┬────────────────────────────┘
                            │
               depends on interface (DIP)
                            ▼
┌────────────────────────────────────────────────────────┐
│             PaymentProvider (Protocol)                 │
│  - create_checkout_session(params)                     │
│  - get_checkout_session(session_id)                    │
│  - get_subscription(subscription_id)                   │
│  - cancel_subscription(subscription_id, at_period_end) │
│  - create_refund(params)                               │
│  - verify_webhook_signature(payload, sig, secret)     │
└───────────▲────────────────────────────────┬───────────┘
            │                                │
  implements│                      implements│
┌───────────┴─────────────┐      ┌───────────┴─────────────┐
│  StripePaymentProvider  │      │   MockPaymentProvider   │
│ (Hosted Checkout,       │      │ (In-memory deterministic│
│  Webhooks HMAC,         │      │  HMAC, 100% offline     │
│  Customer Portal)       │      │  test execution)        │
└─────────────────────────┘      └─────────────────────────┘
```

---

## 2. Product Catalog & Monetization Models

Products and prices are maintained in the database catalog:

| Model | Table | Description |
|---|---|---|
| `Product` | `products` | Core catalog item (`sku`, `name`, `product_type`, `is_active`) |
| `ProductPrice` | `product_prices` | Currency & price in cents (`amount_cents`, `billing_interval`) |
| `ProductEntitlement` | `product_entitlements` | Features or quotas unlocked by the product |

### Product Classifications (`ProductType`)

1. **Subscriptions (`subscription`)**:
   - **Gratuit** provides the free allowances.
   - **Essentiel, Intensif, VIP Examen** are the current paid monthly plans, published via `/api/v1/learning/packages`.
   - **TEF Réussite Pro** remains in historical subscriptions and orders. The public billing catalog and checkout exclude it from new sales.
2. **Credit Packs (`credit_pack`)**:
   - One-time credit bundles (e.g. 10, 25, 50, or 100 credits) allowing students to purchase à la carte AI corrections, mock evaluations, or human tutor sessions.
3. **Teacher Lessons (`teacher_lesson`)**:
   - One-on-one live video coaching sessions with certified teachers.
4. **Writing Corrections (`writing_correction`)**:
   - Human-evaluated TEF expression écrite essays.
5. **AI Usage (`ai_usage`)**:
   - On-demand AI evaluations for writing and speaking.

---

## 3. Entitlements & Learning Access Engine

Feature access is coordinated centrally by `EntitlementService` and `LearningAccess` (`app/modules/billing/learning_access.py` and `entitlements.py`).

### Tier Allowances & Quota Rules

```
                      User requests a feature
                      (e.g., ai_writing, mock_test)
                                 │
                                 ▼
                     Is user an Administrator?
                     ├── YES ──► Access Granted (Unlimited)
                     └── NO
                                 ▼
                     Active Subscription / Prep Plan?
                     ├── YES (Exercises / Mock Tests) ──► Access Granted (Unlimited)
                     └── NO
                                 ▼
                     Free Tier Quota Remaining?
                     (10 exercises/day, 1 mock test/month, 1 trial AI eval)
                     ├── YES ──► Access Granted (Consumes Free Quota)
                     └── NO
                                 ▼
                     Sufficient Credit Balance?
                     (e.g., 1 credit for AI writing, 2 for speaking)
                     ├── YES ──► Requires Confirmation ──► Deduct Credits
                     └── NO  ──► Access Blocked (Prompt to Upgrade or Buy Credits)
```

### Credit Costs per Action (`FEATURE_CREDIT_COSTS`):
- **AI Writing Evaluation (`ai_writing`)**: 1 credit
- **AI Speaking Practice (`ai_speaking`)**: 2 credits
- **Human Writing Correction (`human_writing`)**: 5 credits
- **Teacher 1h Private Lesson (`teacher_lesson`)**: 10 credits
- **Extra Full Mock Test (`mock_test`)**: 2 credits

### Monthly Subscription AI Allowance:
Active TEF Prep subscribers receive **20 AI credits** every billing cycle (`CreditGrantType.SUBSCRIPTION_ALLOWANCE`), which expire at the end of the subscription period (`current_period_end`).

---

## 4. Credits Management System

Credits represent platform currency for variable AI and teacher workloads (`app/modules/billing/credits_service.py`).

### Key Mechanics:
1. **Row-Level Concurrency Protection**:
   All balance updates acquire a PostgreSQL pessimistic lock:
   ```python
   stmt = select(CreditAccount).where(CreditAccount.user_id == user_id).with_for_update()
   ```
2. **Tranche-Based Grant Tracking (`CreditGrant`)**:
   - Every grant tracks `initial_credits`, `remaining_credits`, `grant_type`, `expires_at`, and `allowed_features`.
   - Grant types: `PURCHASE`, `SUBSCRIPTION_ALLOWANCE`, `PROMOTIONAL_GRANT`, `ADMIN_GRANT`.
3. **FIFO & Expiration-First Consumption Engine**:
   - When credits are spent, tranches with the **soonest expiration date** are consumed first.
   - Non-expiring purchased credits are consumed after expiring subscription allowances.
   - Every consumption generates an immutable `CreditConsumption` audit record.
4. **Double-Entry Ledger Integration**:
   - Every grant and consumption automatically records a `BillingLedgerEntry` with `entry_type = CREDIT_GRANT` or `CREDIT_CONSUMPTION`.

---

## 5. Teacher Booking & Monetization Mutex

To prevent concurrent race conditions where two students attempt to book and pay for the same teacher slot at the same time:

### Slot Reservation Mutex (`BookingReservation`):
1. **Reservation Hold**:
   - When a student initiates checkout for a teacher slot, a `BookingReservation` is created with `status = ReservationStatus.HELD` and a 15-minute expiration (`expires_at`).
   - The slot identifier format is `"{teacher_id}_{start_time}_{end_time}"`.
   - The query uses `with_for_update()` to enforce mutual exclusion at the database level.
2. **Checkout Execution**:
   - The Stripe checkout session is linked to the reservation ID.
3. **Fulfillment on Webhook**:
   - When `checkout.session.completed` arrives, the reservation status transitions from `HELD` to `PAID`.
   - The official `TeacherBooking` is created with status `CONFIRMED`.
4. **Earnings & Platform Commission**:
   - The platform takes a **20.00% commission** (`commission_rate_bps = 2000`).
   - A `TeacherEarning` record is created:
     - `gross_amount_cents`: Total paid by student.
     - `platform_fee_cents`: 20% commission kept by TEF platform.
     - `net_amount_cents`: 80% payable to the teacher.
     - `status`: `PENDING` (until payout reconciliation).

---

## 6. Checkout Pipeline & Payment Processing

### End-to-End Sequence:

```mermaid
sequenceDiagram
    autonumber
    actor Student
    participant Web as Frontend SPA
    participant API as FastAPI Backend
    participant DB as PostgreSQL
    participant Stripe as Stripe API / Webhooks

    Student->>Web: Selects Plan or Credit Pack
    Web->>API: POST /billing/checkout {price_id, coupon_code, teacher_reservation_id}
    API->>DB: Query ProductPrice & validate active status
    API->>DB: Apply Coupon & Calculate Tax (TaxService)
    API->>DB: Insert Order (status = PENDING)
    API->>Stripe: create_checkout_session(...)
    Stripe-->>API: CheckoutSessionResult (session_id, checkout_url)
    API->>DB: Save session_id in Order metadata
    API-->>Web: Return {session_id, checkout_url}
    Web->>Stripe: Redirect Student to Stripe-hosted Checkout
    Student->>Stripe: Enters Card / Apple Pay / Google Pay & confirms
    Stripe->>API: POST /billing/webhook/stripe (Cryptographically signed payload)
    API->>API: Verify HMAC Signature & check idempotency
    API->>DB: Update Order (status = PAID, paid_at = now)
    API->>DB: Record BillingLedgerEntry (PAYMENT)
    API->>DB: Grant Subscription / Credits / Confirm Teacher Booking
    API-->>Stripe: HTTP 200 OK
    Stripe-->>Web: Redirect Student to /checkout/success?session_id=...
    Web->>API: GET /billing/checkout/{session_id} (Read-only status check)
    API-->>Web: {paid: true, order_number: "ORD-..."}
```

---

## 7. Webhook Ingestion & Idempotency

Webhooks are processed through a strictly ordered pipeline in `BillingService.process_webhook_event()`:

1. **Raw Payload Preservation**:
   - The raw byte stream is retrieved via `request.body()` before JSON parsing, ensuring exact HMAC-SHA256 signature verification.
2. **Signature Verification**:
   - Validated against `STRIPE_WEBHOOK_SECRET`. Invalid signatures return `HTTP 400` immediately.
3. **Idempotency Guard (`payment_webhook_events`)**:
   - Query `(provider, provider_event_id)`.
   - If `status == PROCESSED`: returns `HTTP 200 {status: "already_processed"}` without executing duplicate side-effects.
   - If new: creates a record with `status = RECEIVED` within an atomic transaction.
4. **Event Routing**:
   - `checkout.session.completed` / `payment_intent.succeeded`: Marks order `PAID`, fulfills items (grants credits, provisions subscriptions, or confirms teacher bookings).
   - `invoice.payment_succeeded`: Advances subscription billing period (`current_period_end`), grants the recurring 20 AI credits allowance, and records recurring ledger entries.
   - `customer.subscription.deleted`: Marks subscription as `CANCELLED` or `EXPIRED`.
   - `charge.refunded`: Transitions order to `REFUNDED` or `PARTIALLY_REFUNDED`, records ledger reversal.

---

## 8. Subscription Lifecycle Management

```
               [ User Completes Checkout ]
                           │
                           ▼
                       [ ACTIVE ] ◄───────────────┐
                           │                      │
       Student clicks      │   Automatic          │ Student clicks
    "Cancel Subscription"  │   Renewal Fails      │ "Resume Subscription"
                           │                      │ before period end
                           ▼                      │
             ┌───────────────────────────┐        │
             │   ACTIVE (Cancelling)     ├────────┘
             │ cancel_at_period_end=True │
             └─────────────┬─────────────┘
                           │ current_period_end reached
                           ▼
                      [ EXPIRED ]
```

### Key Policies:
- **Cancellation at Period End**:
  When a user cancels via `/billing/subscription/cancel`, the subscription is **not** immediately terminated. Instead, `cancel_at_period_end` is set to `True`. The student keeps full premium access until `current_period_end`.
- **Self-Service Resumption**:
  Students can resume a scheduled cancellation at any time before `current_period_end` via `/billing/subscription/resume`.
- **Stripe Customer Portal**:
  `POST /billing/portal` creates a short-lived Stripe payment-method update session for the signed-in student's current Stripe customer. Enable payment-method updates in the Stripe Customer Portal configuration. Add the frontend origin to `CHECKOUT_ALLOWED_ORIGINS` or `CORS_ORIGINS`. Subscription cancellation and resumption use the existing application actions.
- **Student billing workspace**. `/billing` brings subscription controls, credits, payments, and referral progress into one workspace. Existing subscription, order and usage links open the relevant section. Download links appear when an invoice PDF is available.
- **Referral credits**. The billing portal uses the existing invitation and reward records. Credits are awarded after the invitee verifies their email, finishes the diagnostic and practices on three distinct days. These credits follow the existing AI feature restrictions, monthly cap and expiry.
- **Included usage**. The Credits tab reads each account’s effective allowances from `/api/v1/students/me/allowances`, including the free tier. Timed oral practice uses seconds. Corrections, tests and exercises use counts. The response includes the current limit, remaining allowance and reset from the same access engine used when starting an activity.
- **Oral practice and evaluations**. The conversation allowance and its session feedback are included in eligible plans. The wallet covers separate eligible oral evaluations at the server’s per-evaluation rate after included evaluation access is used. The session feedback access endpoint checks that specific session for an existing reservation or included practice before showing a cost.
- **Pack Urgence IA**. The student Credits tab offers one-time EUR checkout at €12 to active Essentiel, Intensif and VIP Examen subscribers. Each confirmed payment supplies 45 minutes of live conversation and 10 writing corrections. Included plan usage is reserved first. The purchased balance pauses outside an active eligible subscription and becomes usable on resubscription. Fully refunded orders have no usable balance. Checkout return only reports payment state from the server.
- **Wallet activity**. The wallet shows valid grants by source, their remaining amount and eligible activities, and the source charged for each recent debit. Referral grants are linked through the recorded reward grant. Wallet credits and included allowances are shown independently.

---

## 9. Ledger, Invoicing, Taxes & Refunds

### Double-Entry Financial Ledger (`BillingLedgerEntry`)
Every movement of currency or credits is permanently logged in `billing_ledger_entries`:
- Entry Types: `PAYMENT`, `REFUND`, `CREDIT_GRANT`, `CREDIT_CONSUMPTION`, `TEACHER_EARNING`, `PLATFORM_COMMISSION`, `ADJUSTMENT`.
- Provides an audit trail for accounting reconciliation.

### Taxes (`TaxService`)
- Operates on integer basis points (`rate_bps`, e.g. 2000 = 20.00% VAT).
- Computes `tax_cents = (subtotal_cents * rate_bps) // 10000`.
- Extensible to support external providers (Stripe Tax, TaxJar, Avalara).

### Refunds (`RefundService`)
- Handled by platform administrators via `POST /billing/admin/refund`.
- Supports partial and full refunds with pessimistic locking on `Order`.
- Calls the payment provider refund API (`provider.create_refund`).
- Records debit reversals in the ledger and automatically adjusts remaining credit grants or teacher earnings.

---

## 10. Frontend User Experience

The frontend billing experience is located in `apps/web/src/features/billing/`:

1. **Pricing Page (`/pricing` / `features/learning/PricingPage.tsx`)**:
   - Compares the free plan and the current monthly plans, with purchase availability from the learning catalog.
2. **Billing Hub (`/billing` / `BillingHubPage.tsx`)**:
   - `CurrentPlanHero`: Displays current plan, renewal date, and cancellation/resume triggers.
   - `PlanCatalogSection`: Displays the same current monthly offers as the pricing page.
   - `LearningAccessPanel`: Included free or subscription allowances, usage, and renewal.
   - `CreditBalanceSection`: Active credit balances by source and activity, expiration, top-ups, and recent credit debits.
   - `EntitlementsSection`: Progress bars for daily/monthly free allowances and subscription limits.
   - `InvoicesSection` & `PaymentHistorySection`: Downloadable receipt history and order status.
3. **Checkout Page (`/checkout` / `CheckoutPage.tsx`)**:
   - Validates server session, calculates tax and coupons, redirects smoothly to Stripe.
4. **Teacher Earnings (`/teacher/earnings` / `TeacherEarningsPage.tsx`)**:
   - Dedicated portal for certified instructors to track completed lessons, net earnings, and payout statuses.
5. **Admin Billing (`/admin/billing` / `AdminBillingPage.tsx`)**:
   - Administrative dashboard for ledger auditing, manual credit grants, and issuing refunds.

---

## 11. Code Map & Key References

### Backend (`apps/api/app/modules/billing/`)
- [models.py](../apps/api/app/modules/billing/models.py): Database schema for products, prices, orders, subscriptions, credits, reservations, and ledger.
- [enums.py](../apps/api/app/modules/billing/enums.py): Domain enums (`ProductType`, `SubscriptionStatus`, `OrderStatus`, `LedgerEntryType`).
- [service.py](../apps/api/app/modules/billing/service.py): Core checkout session generation, catalog queries, webhook dispatcher, and subscription lifecycle.
- [credits_service.py](../apps/api/app/modules/billing/credits_service.py): Pessimistic locking balance operations, FIFO grant tranche consumption.
- [learning_access.py](../apps/api/app/modules/billing/learning_access.py): Daily/monthly free allowances, subscription checks, and credit fallback decisions.
- [entitlements.py](../apps/api/app/modules/billing/entitlements.py): High-level feature gating and quota enforcement.
- [teacher_billing.py](../apps/api/app/modules/billing/teacher_billing.py): 15-minute slot reservation mutex and 20% platform commission calculation.
- [refund_service.py](../apps/api/app/modules/billing/refund_service.py): Admin refund processor with ledger reversals.
- [tax_service.py](../apps/api/app/modules/billing/tax_service.py): Integer minor unit tax calculation.
- [router.py](../apps/api/app/modules/billing/router.py): REST API endpoints for checkout, webhooks, portal, subscriptions, and credits.
- [schemas.py](../apps/api/app/modules/billing/schemas.py): Pydantic validation schemas.

### Provider Integrations (`apps/api/app/integrations/payments/`)
- [base.py](../apps/api/app/integrations/payments/base.py): Abstract `PaymentProvider` protocol.
- `apps/api/app/integrations/payments/stripe.py`: Stripe Checkout, Customer Portal, and HMAC webhook signature verification.
- `apps/api/app/integrations/payments/mock.py`: In-memory mock provider for hermetic testing.

### Frontend (`apps/web/src/features/billing/`)
- [BillingHubPage.tsx](../apps/web/src/features/billing/BillingHubPage.tsx): Main billing hub with plan details, usage, and invoices.
- [PricingPage.tsx](../apps/web/src/features/learning/PricingPage.tsx): Current learning plans and their benefits.
- [CurrentPlanHero.tsx](../apps/web/src/features/billing/components/CurrentPlanHero.tsx): Current plan overview, renewal dates, and status badges.
- [CreditBalanceSection.tsx](../apps/web/src/features/billing/components/CreditBalanceSection.tsx): Student credit wallet and grant breakdown.
- [TeacherEarningsPage.tsx](../apps/web/src/features/billing/TeacherEarningsPage.tsx): Instructor commission summary and payout history.

## Financial verification and access invariants

Resolve access through feature keys, current grants, subscriptions, allowance
records, and eligible credits. Domain features call the billing service rather
than embedding product names or historical free-trial counts. Usage and provider
cost records retain user, feature, model, token/audio quantity, cost, and timestamp.

Keep amounts in integer minor units and commission rates in basis points. A
rounded fee uses `(gross_cents * rate_bps + 5000) // 10000`. Financial corrections
append compensating ledger entries linked to the original transaction. Lock the
account/grants during consumption and spend eligible expiring grants first under
the current policy. Preserve source restrictions and expiry when restoring access.

Booking checkout binds its reservation to the payment session. Confirmed payment
fulfills once and appends earnings/fees. Expired holds release the slot. Refunds
lock the order, bound the amount by its unrefunded balance, and record provider
identity plus compensating entries and any teacher earning reversal.

Reconcile pending orders against authoritative provider state, negative balances,
expired holds, and gross/net/fee arithmetic. Test duplicate/out-of-order webhooks,
lost responses, checkout replacement races, concurrent consumption, refunds, and
subscription-period changes. Current service and migration constraints determine
exact statuses and schedule defaults.
