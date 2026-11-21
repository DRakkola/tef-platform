# Landing, account, and diagnostic entry journey

The public entry flow keeps the agreed diagnostic-first experience. Account
creation happens before results, and existing members can sign in directly.

## User paths

| Visitor | Path | Destination |
| --- | --- | --- |
| New visitor, main action | Home → diagnostic introduction → guest reading test → account gate → signup or sign-in | Saved diagnostic results, then a reading activity |
| New visitor, account first | Home → “Créer un compte d’abord” → signup | Diagnostic introduction |
| Existing member | Home → “Se connecter” → sign-in | Student, teacher, or administrator workspace |
| Visitor who already completed a diagnostic | Results account gate → signup/sign-in | The same persisted result; no repeated test |
| Account awaiting confirmation | Signup → confirmation instructions → confirmation link/sign-in | Original destination, including the diagnostic result |
| Unconfirmed member returning to sign-in | Sign-in → confirmation instructions → resend if needed | Original destination after confirmation |

## Landing page

The public homepage describes the learning journey rather than infrastructure
health. Its primary action opens `/diagnostic`; the account gate is explained
before the test. The introduction describes the reading-only scope, estimated
effort, and preliminary nature of the result. FAQs explain account timing,
resume behavior, and the absence of official certification claims.

Returning members can open their workspace directly. A secondary account-first
path remains available, with the diagnostic as the next step after signup.
There are no demo credentials, fabricated scores, testimonials, or usage counts.

## Authentication behavior

- Login and registration share a contextual screen. Visitors arriving from a
  diagnostic result see “Diagnostic sauvegardé” and an explanation of the next
  step. Switching tabs preserves the result destination.
- Forms use React Hook Form and Zod, labelled shadcn inputs and selectors,
  field-level errors, password visibility controls, and pending states.
- Registration distinguishes the target level from an assessed level. An
  invitation code can be supplied when applicable; code-based registration goes
  through the backend's invitation validation.
- A successful registration with a usable session returns directly to the saved
  result, or to `/diagnostic` for account-first students. Regular sign-in defaults
  to `/dashboard`, `/teacher`, or `/admin` according to the server-returned role.
- Internal return paths are validated. External URLs, backslashes, control
  characters, and login/register loops are rejected. Protected-route query
  parameters and fragments are preserved.
- When the identity provider requires email confirmation, successful signup does
  not imply successful sign-in. The confirmation screen offers resend, correction
  of the email address, and a link back to sign-in. No result is displayed before
  authentication. An `email_not_confirmed` response on sign-in reaches the same
  confirmation step.
- Provider confirmation links include the safe original destination. The
  deployment must allow the application's confirmation redirect URL in its
  existing identity-provider configuration. No provider settings or production
  accounts were changed by this implementation.
- A provider-accepted signup is not retried against another registration endpoint
  when loading the application profile fails. The UI asks the user to sign in
  again rather than attempting to create another account.
- Guest ownership transfer and existing-account reconciliation remain on the
  server. See [the reading diagnostic contract](DIAGNOSTIC_READING_FLOW.md).
- Floating feedback controls are hidden on public landing, authentication, and
  diagnostic pages so they do not cover the primary task on mobile.

## Verification

Frontend tests cover navigation, form validation, account-first signup,
post-diagnostic signup, switching auth modes, role destinations, safe return
paths, confirmation, resend failures, and prevention of duplicate registration.

Run from `apps/web`:

```sh
pnpm exec vitest run tests/LandingJourney.test.tsx tests/AuthFlow.test.tsx tests/AuthNavigation.test.ts tests/AuthVerification.test.tsx tests/DiagnosticJourney.test.tsx
pnpm exec tsc -b
pnpm lint
pnpm build
```

`tests/diagnostic.browser.mjs` now begins at the homepage, checks the returning-member
entry, takes the guest diagnostic, submits the signup form, and opens the saved
result and recommended activity link. It also checks desktop/mobile layouts and
return-destination preservation when switching auth modes. API and identity-service
requests in that fixture are intercepted, so it sends no real confirmation emails
and changes no live records. Existing backend tests separately cover ownership,
claim, scoring, eligibility, and access control.
