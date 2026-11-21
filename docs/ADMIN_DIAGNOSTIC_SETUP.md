# Configure the public reading diagnostic

Open **Admin → Contenu & Pédagogie → Diagnostic de lecture**, at
`/admin/diagnostic`. A shortcut is also available from **Simulations & Épreuves**.
Opening a diagnostic in the standard assessment editor redirects to this page.

## Operator workflow

1. Review the public status and the **Banque admissible** card. It counts eligible
   published reading questions from the active taxonomy, grouped into A2/B1/B2.
   Other response formats and questions outside this scope are not counted.
2. Edit the public title, presentation, and minimum/maximum question counts
   (between 10 and 15). Four initial calibration items, the 24-hour resume window,
   and the seven-day retake interval follow the agreed reading-diagnostic policy.
3. Save a draft. This does not change the live diagnostic.
4. Review the saved settings and publish. Publication requires enough eligible
   questions and coverage of all three levels. Unsaved changes must be saved first.
   The server rechecks readiness and rejects a draft changed by another admin.
5. Open the public page to verify its availability.

The adaptive diagnostic selects from the shared question bank. **Do not create
sections or copy questions into a diagnostic assessment.** The standard assessment
publication validator now understands this pool-based structure; ordinary exam
simulations still require sections and questions.
The student simulation catalog and its recommendations exclude the adaptive
diagnostic; its entry point remains `/diagnostic`.

Publishing a replacement creates a new assessment definition and retires the
previous public definition in the same transaction. Existing attempts retain
their original definition, parameters, answers, and results. A new definition
does not bypass the reading retake policy.

To stop new public starts, use **Retirer de l’accès public** and confirm in the
sheet. Attempts and results remain stored. The latest settings remain available
as the starting values for a new draft. Startup seeding respects saved drafts and
retired definitions; it does not silently reactivate a withdrawn diagnostic.

## Why `DIAGNOSTIC_NOT_AVAILABLE` occurred

The public endpoint requires a published reading assessment with
`is_diagnostic = true`. A published question bank alone does not create that
definition. The original administration interface did not expose this setup,
and its section-based publishing validator could not publish an adaptive
diagnostic without sections.

On 21 November 2026, the configured database had no diagnostic definition and
173 eligible published questions (A2: 62, B1: 86, B2: 25). A default definition was
created and published through the application services, with a version snapshot
and audit events. The bank was not republished or retagged. The public overview
was subsequently verified with HTTP 200 using the configured database.

## API and validation

- `GET /api/v1/admin/diagnostic`: public status, saved draft, settings, and bank readiness.
- `PUT /api/v1/admin/diagnostic/draft`: save a validated draft.
- `POST /api/v1/admin/diagnostic/{draft_id}/publish`: publish the reviewed draft,
  requiring its `expected_updated_at` value to prevent stale publication.
- `POST /api/v1/admin/diagnostic/{assessment_id}/unpublish`: withdraw the current
  public definition without deleting attempt history.

Every route requires the admin role. Cookie-authenticated changes require CSRF
validation. Publication and seed decisions use the same PostgreSQL transaction
lock. No schema migration or manual database schema edits are required.

The new screen requires the updated API and web application. Restart a local API
that is running without automatic reload; a deployed application needs the updated
build to expose the new admin routes.

## Checks

From `apps/api`:

```sh
uv run pytest tests/test_admin_diagnostic_setup.py tests/test_diagnostic_reading.py tests/test_guest_diagnostic.py -q
```

From `apps/web`:

```sh
pnpm exec vitest run tests/AdminDiagnosticSetup.test.tsx tests/AdminContentStudio.test.tsx
pnpm exec tsc -b
pnpm build
```

`node tests/admin-diagnostic.browser.mjs` verifies menu access, draft creation,
publication, mobile layout, and withdrawal confirmation against isolated fixtures.
It uses the same `DIAGNOSTIC_QA_URL`, `DIAGNOSTIC_QA_OUTPUT`, and optional
`PLAYWRIGHT_CHANNEL` settings as the student diagnostic browser fixture. It never
publishes, withdraws, or modifies live content.
