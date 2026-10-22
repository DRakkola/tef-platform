# Guest Diagnostic — Phase 5 Frontend Journey Report

Phase 5 delivers the public diagnostic **frontend journey**: landing page →
start diagnostic as a guest → complete → sign in / sign up → claim guest attempt
→ unlock the same persisted results. It consumes the verified Phase 2–4 backend
contracts and duplicates no eligibility or scoring logic in the browser
(the server stays the source of truth).

No backend schema changes, no auth-system rewrite, and no new frontend
dependencies were introduced.

## Scope delivered

1. Repaired the two broken diagnostic files (syntax, mojibake, non-existent imports).
2. A guest attempt hook driven by the shared `apiClient` and the `/guest/diagnostic` contracts.
3. A public adaptive-diagnostic landing page (`/diagnostic`).
4. Public routes for taking (`/diagnostic/:attemptId`) and results
   (`/diagnostic/:id/results`).
5. A "Démarrer le diagnostic" call-to-action on the home page for visitors.
6. Claim-on-authentication wired into `AuthContext` after every successful
   login/register path.
7. A results gate that honours `403 RESULTS_REQUIRE_ACCOUNT` with a
   create-account CTA and never renders scores/levels for guests.
8. Return-URL preservation across the diagnostic → login/register → results hop.
9. Frontend integration tests for the whole journey.

## 1. Broken-file repair

- `apps/web/src/features/assessments/useDiagnosticAttempt.ts`
  - Removed the malformed `headers["Authorization"] = Bearer ` statement and the
    stale `localStorage` token assumption.
  - Fixed the corrupt URLs (`/api/v1/attempts//diagnostic/next`,
    `/api/v1/attempts//answers/`) to the correct
    `/api/v1/guest/diagnostic/attempts/{id}/next` and `.../answers/{questionId}`.
  - Rewrote the hook on top of `apiClient` with `credentials: "include"` so the
    HttpOnly `guest_session` cookie (and the CSRF double-submit header) are used.
  - Added `submitDiagnostic()` and locked-completion state.
- `apps/web/src/features/assessments/DiagnosticReadingPage.tsx`
  - Fixed the mojibake French strings, the broken template literals
    (`/attempts//results`, `? / min - max`), and the non-existent
    `@/components/ErrorState` import (now `@/components/common/ErrorState`).
  - Replaced the missing `@/components/ui/radio-group` import with the
    project's own `AnswerGroup`/`AnswerOption` answer primitives.

## 2. Guest attempt hook

`apps/web/src/features/assessments/useDiagnosticAttempt.ts`

- Uses the shared `apiClient` (Bearer token when signed in, CSRF cookie for
  guests) for `next`, `answers`, and `submit`.
- Server-driven: the hook never computes scores or decides eligibility; it only
  renders the question the server returns and reports `finished`.
- `submitDiagnostic()` records `results_require_account`; a
  `RESULTS_REQUIRE_ACCOUNT` `ApiError` is treated as success-with-locked-results
  rather than a failure.

## 3. Landing page

`apps/web/src/features/assessments/DiagnosticLandingPage.tsx`

- Loads the public overview from `GET /api/v1/guest/diagnostic`.
- "Démarrer le diagnostic" performs `POST /api/v1/guest/session` (idempotent
  while the session is valid) then `POST /api/v1/guest/diagnostic/attempts`, and
  navigates to `/diagnostic/{attemptId}`.
- Copy follows `docs/READINESS_COPY.md` (uses « niveau estimé » and the
  internal-estimate disclaimer).

## 4. Public routes

`apps/web/src/routes/AppRoutes.tsx`

- `/diagnostic` → `DiagnosticLandingPage`
- `/diagnostic/:attemptId` → `DiagnosticReadingPage`
- `/diagnostic/:id/results` →
  `AssessmentResultsPage endpointBase="/guest/diagnostic/attempts"`

The results page reuses the existing results components; only the results
endpoint base differs, so the visitor sees the same persisted attempt they
started once (and only once) they have an account.

## 5. Home-page CTA

`apps/web/src/routes/HomePage.tsx`

- Visitors now see a primary "Démarrer le diagnostic" link to `/diagnostic`
  alongside the existing login/register actions.

## 6. Claim on authentication

`apps/web/src/features/auth/AuthContext.tsx`

- `claimGuestDiagnostic()` best-effort `POST /api/v1/guest/claim` using
  `apiClient` + `credentials: "include"`. Ownership is derived from the HttpOnly
  guest cookie only; the call is a no-op when there is nothing to claim and
  never fails an otherwise successful authentication.
- Invoked after each successful login/register path (Supabase session and
  backend fallback).

## 7. Results gating

`apps/web/src/features/assessments/useAssessmentResults.ts` and
`AssessmentResultsPage.tsx`

- The hook now calls `apiClient` (Bearer + CSRF, `credentials: "include"`) and
  exposes `requiresAccount`, set when the API returns
  `403 RESULTS_REQUIRE_ACCOUNT`.
- The page renders a locked card ("Créez un compte pour débloquer vos
  résultats") with "Créer un compte gratuit" / "J'ai déjà un compte" actions,
  and it renders no score, estimated level, skill score, correction,
  explanation, or recommendation for guests.
- Other 403s (ownership, CSRF, authorization) remain generic errors and are not
  confused with the account gate.

## 8. Return-URL preservation

`apps/web/src/features/auth/LoginPage.tsx`

- The post-auth destination now resolves from (in order) router `state.from`,
  a safe `?next=` query parameter, then the role-based default. The locked
  results CTA sends users to `/register` / `/login` with
  `state.from = { pathname: "/diagnostic/{id}/results" }`, so a guest lands
  back on their own persisted results after creating an account.

## 9. Supabase token freshness

Per the steering decision, the existing app-wide Bearer convention is kept and
no second, cookie-based auth flow was introduced for results/claim. Supabase
remains the source of truth for the access token: the token mirrored into
`localStorage["auth_token"]` is refreshed by the existing Supabase
`onAuthStateChange` listener, and `apiClient` reads it synchronously for all
calls.

## Tests

`apps/web/tests/DiagnosticJourney.test.tsx` (4 tests):

1. Landing page loads the public overview and starts an attempt
   (`/guest/session` before `/guest/diagnostic/attempts`).
2. Taking page renders a server question, PUTs the answer, submits, and reaches
   the locked-completion state with no score/level leaked.
3. Guest results page shows the create-account CTA on
   `RESULTS_REQUIRE_ACCOUNT` and renders no score.
4. Login preserves a `?next=` return URL after authentication.

## Verification gates (frontend, from `apps/web`)

- `pnpm exec tsc -b` → **0 errors** (baseline had errors only in the two broken
  diagnostic files, now fixed).
- `pnpm lint` (oxlint) → **exit 0** (warnings only, matching existing files).
- `pnpm test` (vitest) → **53 files, 474 tests passed**.
- No new dependencies. No backend changes were required.
